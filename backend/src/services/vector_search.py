"""
检索服务 - 向量检索 + 关键词检索
"""

from typing import List, Dict, Optional
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
import numpy as np


class VectorSearchService:
    """向量检索服务"""

    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session

    async def search_chunks(
        self, query_embedding: List[float], top_k: int = 5, threshold: float = 0.4
    ) -> List[Dict]:
        """
        检索文档分块向量

        Args:
            query_embedding: 查询向量
            top_k: 返回结果数量
            threshold: 相似度阈值

        Returns:
            检索结果列表
        """
        from ..models.doc_chunk import DocChunk

        query = (
            select(DocChunk)
            .where(DocChunk.chunk_level == 1)
            .where(DocChunk.embedding.isnot(None))
            .order_by(DocChunk.embedding.cosine_distance(query_embedding))
            .limit(top_k * 2)
        )

        result = await self.db_session.execute(query)
        chunks = result.scalars().all()

        results = []
        for chunk in chunks:
            distance = float(chunk.embedding.cosine_distance(query_embedding))
            similarity = 1 - distance

            if similarity >= threshold:
                parent_chunk = await self._get_parent_chunk(chunk)
                if parent_chunk:
                    results.append(
                        {
                            "type": "chunk",
                            "content": parent_chunk.content,
                            "score": similarity,
                            "doc_id": str(chunk.doc_id),
                            "chunk_id": str(parent_chunk.chunk_id),
                            "source": "vector",
                        }
                    )

        return results[:top_k]

    async def search_images(
        self, query_embedding: List[float], top_k: int = 3, threshold: float = 0.4
    ) -> List[Dict]:
        """
        检索图片向量（(summary_vec + detail_vec）

        Args:
            query_embedding: 查询向量
            top_k: 返回结果数量
            threshold: 相似度阈值

        Returns:
            检索结果列表
        """
        from ..models.doc_image import DocImage

        query = (
            select(DocImage)
            .where(DocImage.summary_vec.isnot(None))
            .order_by(DocImage.summary_vec.cosine_distance(query_embedding))
            .limit(top_k * 2)
        )

        result = await self.db_session.execute(query)
        images = result.scalars().all()

        results = []
        for image in images:
            distance = float(image.summary_vec.cosine_distance(query_embedding))
            similarity = 1 - distance

            if similarity >= threshold:
                content = f"[图片: {image.summary}]\n{image.detail_desc}\n上下文: {image.context_text or ''}"
                results.append(
                    {
                        "type": "image",
                        "content": content,
                        "score": similarity,
                        "doc_id": str(image.doc_id),
                        "img_anchor_id": image.img_anchor_id,
                        "source": "vector",
                    }
                )

        return results[:top_k]

    async def search_all(
        self, query_embedding: List[float], top_k: int = 5, threshold: float = 0.4
    ) -> List[Dict]:
        """
        混合检索：文档分块 + 图片向量

        Args:
            query_embedding: 查询向量
            top_k: 返回结果数量
            threshold: 相似度阈值

        Returns:
            检索结果列表
        """
        chunk_results = await self.search_chunks(query_embedding, top_k, threshold)
        image_results = await self.search_images(query_embedding, top_k // 2, threshold)

        all_results = chunk_results + image_results
        all_results.sort(key=lambda x: x["score"], reverse=True)

        return all_results[:top_k]

    async def _get_parent_chunk(self, chunk) -> Optional[object]:
        """
        获取父文档块

        Args:
            chunk: 子文档块

        Returns:
            父文档块
        """
        if chunk.parent_id is None:
            return chunk

        from ..models.doc_chunk import DocChunk

        query = select(DocChunk).where(DocChunk.chunk_id == chunk.parent_id)
        result = await self.db_session.execute(query)
        return result.scalar_one_or_none()
