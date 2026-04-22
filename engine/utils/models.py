"""
数据模型模块

定义统一的检索结果格式
"""

from dataclasses import dataclass
from typing import Optional
from enum import Enum


class ResultType(Enum):
    """检索结果类型枚举"""
    CHUNK = "chunk"  # 文档块
    IMAGE = "image"  # 图片


@dataclass
class ChunkSearchResult:
    """文档块检索结果（父子索引）

    检索子块后返回对应的父块内容。

    Attributes:
        chunk_id: 父块 UUID
        content: 父块内容
        score: 相似度分数（子块检索分数）
        matched_child_id: 匹配的子块 UUID（用于追溯）
    """
    chunk_id: str
    content: str
    score: float
    matched_child_id: Optional[str] = None

    def to_dict(self) -> dict:
        """转换为字典格式"""
        return {
            "chunk_id": self.chunk_id,
            "content": self.content,
            "score": self.score,
            "matched_child_id": self.matched_child_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ChunkSearchResult":
        """从字典创建实例"""
        return cls(
            chunk_id=data["chunk_id"],
            content=data["content"],
            score=data["score"],
            matched_child_id=data.get("matched_child_id"),
        )

    def __repr__(self) -> str:
        return f"ChunkSearchResult(id={self.chunk_id}, score={self.score:.4f})"


@dataclass
class RAGSearchResult:
    """统一的 RAG 检索结果包装类

    用于统一封装文档块和图片的检索结果，通过 type 字段区分类型。

    Attributes:
        result_type: 结果类型 (chunk 或 image)
        score: 相似度分数或 RRF 融合分数，越高越相关
        chunk_id: 文档块 UUID（仅当 result_type=chunk 时有效）
        content: 文档块内容或图片摘要内容
        img_id: 图片数据库自增 ID（仅当 result_type=image 时有效）
        img_anchor_id: 图片锚点 ID（唯一标识，仅当 result_type=image 时有效）
        img_path: 图片存储路径（仅当 result_type=image 时有效）
        summary: 图片概述（仅当 result_type=image 时有效）
        detail_desc: 图片详细描述（仅当 result_type=image 时有效）
    """
    result_type: ResultType
    score: float

    # 文档块相关字段（仅当 result_type=chunk 时有效）
    chunk_id: Optional[str] = None
    content: Optional[str] = None

    # 图片相关字段（仅当 result_type=image 时有效）
    img_id: Optional[int] = None
    img_anchor_id: Optional[str] = None
    img_path: Optional[str] = None
    summary: Optional[str] = None
    detail_desc: Optional[str] = None

    def is_chunk(self) -> bool:
        """判断是否为文档块结果"""
        return self.result_type == ResultType.CHUNK

    def is_image(self) -> bool:
        """判断是否为图片结果"""
        return self.result_type == ResultType.IMAGE

    def get_display_content(self) -> str:
        """获取用于显示的文本内容"""
        if self.is_chunk():
            return self.content or ""
        elif self.is_image():
            parts = []
            if self.summary:
                parts.append(self.summary)
            if self.detail_desc:
                parts.append(self.detail_desc)
            return " ".join(parts) if parts else ""
        return ""

    def to_dict(self) -> dict:
        """转换为字典格式"""
        result = {
            "result_type": self.result_type.value,
            "score": self.score,
        }

        if self.is_chunk():
            result["chunk_id"] = self.chunk_id
            result["content"] = self.content
        elif self.is_image():
            result["img_id"] = self.img_id
            result["img_anchor_id"] = self.img_anchor_id
            result["img_path"] = self.img_path
            result["summary"] = self.summary
            result["detail_desc"] = self.detail_desc

        return result

    @classmethod
    def from_chunk(cls, chunk_id: str, content: str, score: float) -> "RAGSearchResult":
        """从文档块创建 RAGSearchResult"""
        return cls(
            result_type=ResultType.CHUNK,
            score=score,
            chunk_id=chunk_id,
            content=content,
        )

    @classmethod
    def from_image(
        cls,
        img_path: str,
        score: float,
        img_id: Optional[int] = None,
        img_anchor_id: Optional[str] = None,
        summary: Optional[str] = None,
        detail_desc: Optional[str] = None,
    ) -> "RAGSearchResult":
        """从图片创建 RAGSearchResult"""
        return cls(
            result_type=ResultType.IMAGE,
            score=score,
            img_id=img_id,
            img_anchor_id=img_anchor_id,
            img_path=img_path,
            summary=summary,
            detail_desc=detail_desc,
        )

    @classmethod
    def from_dict(cls, data: dict) -> "RAGSearchResult":
        """从字典创建实例"""
        result_type = ResultType(data["result_type"])
        score = data["score"]

        if result_type == ResultType.CHUNK:
            return cls(
                result_type=result_type,
                score=score,
                chunk_id=data.get("chunk_id"),
                content=data.get("content"),
            )
        else:  # IMAGE
            return cls(
                result_type=result_type,
                score=score,
                img_id=data.get("img_id"),
                img_anchor_id=data.get("img_anchor_id"),
                img_path=data.get("img_path"),
                summary=data.get("summary"),
                detail_desc=data.get("detail_desc"),
            )

    def __repr__(self) -> str:
        """字符串表示"""
        if self.is_chunk():
            return f"RAGSearchResult(type=chunk, id={self.chunk_id}, score={self.score:.4f})"
        else:
            identifier = self.img_anchor_id or self.img_id or "unknown"
            return f"RAGSearchResult(type=image, id={identifier}, score={self.score:.4f})"
