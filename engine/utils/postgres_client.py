"""
PostgreSQL 客户端模块

提供向量相似度检索功能，支持多张表的检索
"""

from typing import List, Optional
import psycopg2
from psycopg2.extras import RealDictCursor

from .config import POSTGRES_CONFIGS
from .models import ChunkSearchResult


class ImageSearchResult:
    """图片检索结果

    Attributes:
        img_anchor_id: 图片锚点 ID (唯一标识)
        img_path: 图片存储路径
        section_title: 图片所在章节标题
        summary: 图片概述
        detail_desc: 图片详细描述
        context: 图片上下文文本
        img_type: 图片类型
        score: 相似度分数，范围 0-1，越高越相似
    """

    def __init__(
        self,
        img_anchor_id: str,
        img_path: str,
        section_title: Optional[str] = None,
        summary: Optional[str] = None,
        detail_desc: Optional[str] = None,
        context: Optional[str] = None,
        img_type: Optional[str] = None,
        score: float = 0.0,
    ):
        self.img_anchor_id = img_anchor_id
        self.img_path = img_path
        self.section_title = section_title
        self.summary = summary
        self.detail_desc = detail_desc
        self.context = context
        self.img_type = img_type
        self.score = score

    def __repr__(self) -> str:
        return f"ImageSearchResult(id={self.img_anchor_id}, score={self.score:.4f})"


class PostgresClient:
    """PostgreSQL 向量相似度检索客户端

    提供基于 embedding 向量的相似度检索功能，支持多张表。

    Attributes:
        db_config: 数据库配置
        conn: 数据库连接
    """

    def __init__(self, db_config: Optional[dict] = None):
        """初始化 PostgresClient

        Args:
            db_config: 数据库配置，默认使用 POSTGRES_CONFIGS["default"]
        """
        self.db_config = db_config or POSTGRES_CONFIGS["default"]
        self.conn: Optional[psycopg2.Connection] = None

    def connect(self) -> bool:
        """建立 PostgreSQL 连接

        Returns:
            bool: 连接是否成功
        """
        try:
            self.conn = psycopg2.connect(**self.db_config)
            self.conn.autocommit = True
            return True
        except Exception as e:
            print(f"PostgresClient connect error: {e}")
            return False

    def close(self):
        """关闭 PostgreSQL 连接"""
        if self.conn:
            self.conn.close()
            self.conn = None

    def _check_connection(self):
        """检查连接是否有效"""
        if not self.conn:
            raise RuntimeError(
                "PostgresClient not connected. Call connect() first.")

        # 检查连接是否仍然有效
        try:
            self.conn.cursor().execute("SELECT 1")
        except Exception:
            raise RuntimeError(
                "PostgresClient connection lost. Call connect() again.")

    def _cosine_distance_to_score(self, distance: float) -> float:
        """将余弦距离转换为相似度分数

        余弦距离范围：0-2
        相似度分数范围：0-1 (越高越相似)

        公式：score = 1 - (distance / 2)

        Args:
            distance: 余弦距离

        Returns:
            float: 相似度分数
        """
        return 1 - (distance / 2)

    def search_chunks_with_parent(
        self,
        embedding: List[float],
        top_k: int = 5,
    ) -> List[ChunkSearchResult]:
        """检索 doc_chunks 表（父子索引）

        使用向量相似度检索子块（chunk_level=1, parent_id IS NOT NULL），
        然后返回对应的父块内容。确保返回 top_k 个不同的父块。

        Args:
            embedding: 查询向量 (1536 维)
            top_k: 返回不同父块的数量，默认 5

        Returns:
            List[ChunkSearchResult]: 检索结果列表（不同父块），按相似度降序排列
        """
        self._check_connection()

        # 构建 embedding 字符串
        embedding_str = "[" + ",".join(map(str, embedding)) + "]"

        # 先检索更多的子块（top_k 的 3 倍），以便去重后仍有足够的父块
        fetch_limit = top_k * 10

        query = """
            SELECT
                child.chunk_id AS child_chunk_id,
                parent.chunk_id AS parent_chunk_id,
                parent.content AS parent_content,
                (child.embedding <=> %s::vector) AS distance
            FROM doc_chunks child
            INNER JOIN doc_chunks parent ON child.parent_id = parent.chunk_id
            WHERE child.chunk_level = 1
              AND child.parent_id IS NOT NULL
            ORDER BY distance
            LIMIT %s
        """

        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, (embedding_str, fetch_limit))
            rows = cur.fetchall()

        # 去重父块，保留每个父块的最佳匹配（距离最小的子块）
        parent_map = {}  # parent_chunk_id -> {distance, child_chunk_id, parent_content}

        for row in rows:
            parent_id = row["parent_chunk_id"]
            distance = row["distance"]

            # 如果父块还未记录，或者当前子块的距离更小，则更新
            if parent_id not in parent_map or distance < parent_map[parent_id]["distance"]:
                parent_map[parent_id] = {
                    "parent_chunk_id": parent_id,
                    "parent_content": row["parent_content"],
                    "distance": distance,
                    "child_chunk_id": row["child_chunk_id"],
                }

        # 按距离排序并取 top_k 个不同的父块
        sorted_parents = sorted(parent_map.values(),
                                key=lambda x: x["distance"])[:top_k]

        # 转换为 ChunkSearchResult 列表
        results: List[ChunkSearchResult] = []
        for item in sorted_parents:
            score = self._cosine_distance_to_score(item["distance"])
            result = ChunkSearchResult(
                chunk_id=item["parent_chunk_id"],
                content=item["parent_content"],
                score=score,
                matched_child_id=item["child_chunk_id"],
            )
            results.append(result)

        return results

    def search_images_context(
        self,
        embedding: List[float],
        top_k: int = 5,
        vec_type: str = "summary",
    ) -> List[ImageSearchResult]:
        """检索 doc_images_context 表

        使用向量相似度检索 doc_images_context 表。

        Args:
            embedding: 查询向量 (2048 维)
            top_k: 返回结果数量，默认 5
            vec_type: 向量类型 ("summary" 或 "detail")

        Returns:
            List[ImageSearchResult]: 检索结果列表，按相似度降序排列
        """
        self._check_connection()

        # 确定使用的向量字段
        if vec_type == "detail":
            vec_field = "detail_vec"
        else:
            vec_field = "summary_vec"

        # 构建 embedding 字符串
        embedding_str = "[" + ",".join(map(str, embedding)) + "]"

        query = f"""
            SELECT
                img_anchor_id,
                img_path,
                section_title,
                summary,
                detail_desc,
                context,
                img_type,
                ({vec_field} <=> %s::vector) AS distance
            FROM doc_images_context
            ORDER BY distance
            LIMIT %s
        """

        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, (embedding_str, top_k))
            rows = cur.fetchall()

        # 转换为 ImageSearchResult 列表
        results: List[ImageSearchResult] = []
        for row in rows:
            score = self._cosine_distance_to_score(row["distance"])
            result = ImageSearchResult(
                img_anchor_id=row["img_anchor_id"],
                img_path=row["img_path"],
                section_title=row.get("section_title"),
                summary=row.get("summary"),
                detail_desc=row.get("detail_desc"),
                context=row.get("context"),
                img_type=row.get("img_type"),
                score=score,
            )
            results.append(result)

        return results

    def search_images_direct(
        self,
        embedding: List[float],
        top_k: int = 5,
        vec_type: str = "summary",
    ) -> List[ImageSearchResult]:
        """检索 doc_images_direct 表

        使用向量相似度检索 doc_images_direct 表。

        Args:
            embedding: 查询向量 (2048 维)
            top_k: 返回结果数量，默认 5
            vec_type: 向量类型 ("summary" 或 "detail")

        Returns:
            List[ImageSearchResult]: 检索结果列表，按相似度降序排列
        """
        self._check_connection()

        # 确定使用的向量字段
        if vec_type == "detail":
            vec_field = "detail_vec"
        else:
            vec_field = "summary_vec"

        # 构建 embedding 字符串
        embedding_str = "[" + ",".join(map(str, embedding)) + "]"

        query = f"""
            SELECT
                img_anchor_id,
                img_path,
                section_title,
                summary,
                detail_desc,
                img_type,
                ({vec_field} <=> %s::vector) AS distance
            FROM doc_images_direct
            ORDER BY distance
            LIMIT %s
        """

        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, (embedding_str, top_k))
            rows = cur.fetchall()

        # 转换为 ImageSearchResult 列表
        results: List[ImageSearchResult] = []
        for row in rows:
            score = self._cosine_distance_to_score(row["distance"])
            result = ImageSearchResult(
                img_anchor_id=row["img_anchor_id"],
                img_path=row["img_path"],
                section_title=row.get("section_title"),
                summary=row.get("summary"),
                detail_desc=row.get("detail_desc"),
                img_type=row.get("img_type"),
                score=score,
            )
            results.append(result)

        return results
