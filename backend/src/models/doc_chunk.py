"""
文档分块模型 - DocChunk 表
"""
from sqlalchemy import Column, Integer, Text, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector

from ..core.database import Base


class DocChunk(Base):
    """文档分块表 (父子块结构)"""
    
    __tablename__ = "doc_chunks"
    
    chunk_id = Column(UUID(as_uuid=True), primary_key=True, default=func.gen_random_uuid())
    doc_id = Column(UUID(as_uuid=True), ForeignKey("documents.doc_id", ondelete="CASCADE"), nullable=False)
    parent_id = Column(UUID(as_uuid=True), ForeignKey("doc_chunks.chunk_id", ondelete="CASCADE"), nullable=True)
    content = Column(Text, nullable=False)
    embedding = Column(Vector(1536), nullable=True, comment="仅子块需要生成并存入此向量")
    chunk_level = Column(Integer, nullable=False, default=1, comment="0: 父块 (标题层级), 1: 子块 (检索单元)")
    
    # 关联关系
    document = relationship("Document", back_populates="chunks")
    parent = relationship("DocChunk", remote_side=[chunk_id], backref="children")
    
    def __repr__(self) -> str:
        return f"<DocChunk(chunk_id={self.chunk_id}, doc_id={self.doc_id}, level={self.chunk_level})>"
