"""
文档管理模型 - Document 表
"""
from sqlalchemy import Column, String, DateTime, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from ..core.database import Base


class Document(Base):
    """文档管理表"""
    
    __tablename__ = "documents"
    
    doc_id = Column(UUID(as_uuid=True), primary_key=True, default=func.gen_random_uuid())
    file_name = Column(Text, nullable=False)
    file_hash = Column(Text, nullable=False, unique=True)
    file_path = Column(Text, nullable=False, comment="MinIO 中的对象存储地址")
    parsed_path = Column(Text, nullable=True, comment="MinerU 转换后的原始 Markdown 文本路径")
    postfix = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=func.now())
    
    # 关联关系
    chunks = relationship("DocChunk", back_populates="document", cascade="all, delete-orphan")
    images = relationship("DocImage", back_populates="document", cascade="all, delete-orphan")
    
    def __repr__(self) -> str:
        return f"<Document(doc_id={self.doc_id}, file_name='{self.file_name}')>"
