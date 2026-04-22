"""
图片模型 - DocImage 表
"""
from sqlalchemy import Column, String, Text, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector

from ..core.database import Base


class DocImage(Base):
    """图片表 (多模态 RAG)"""
    
    __tablename__ = "doc_images"
    
    img_anchor_id = Column(Text, primary_key=True)
    doc_id = Column(UUID(as_uuid=True), ForeignKey("documents.doc_id", ondelete="CASCADE"), nullable=False)
    img_path = Column(Text, nullable=False, comment="图片在 MinIO 中的存储路径")
    summary = Column(Text, nullable=True, comment="VLM: 一句话概述")
    detail_desc = Column(Text, nullable=True, comment="VLM: 详细描述")
    context_text = Column(Text, nullable=True, comment="截取的原始 MD 层级上下文")
    summary_vec = Column(Vector(1536), nullable=True, comment="概述向量")
    detail_vec = Column(Vector(1536), nullable=True, comment="细节向量")
    img_type = Column(Text, nullable=True, comment="自动识别：chart, photo, table...")
    postfix = Column(Text, nullable=False)
    
    # 关联关系
    document = relationship("Document", back_populates="images")
    
    def __repr__(self) -> str:
        return f"<DocImage(img_anchor_id={self.img_anchor_id}, doc_id={self.doc_id})>"
