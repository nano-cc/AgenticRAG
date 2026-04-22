"""
数据库模型 - 与 backend 共享相同的模型定义
"""
from sqlalchemy import Column, String, DateTime, Boolean, ForeignKey, BigInteger, Text, Integer, Enum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector
import enum


# ==================== Base ====================
from sqlalchemy.ext.declarative import declarative_base
Base = declarative_base()


# ==================== Enums ====================
class TaskStatusEnum(str, enum.Enum):
    """任务状态枚举"""
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    REVOKED = "REVOKED"


# ==================== Models ====================
class Session(Base):
    """会话表"""
    __tablename__ = "sessions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=func.gen_random_uuid())
    title = Column(String(500), nullable=False, default="新会话")
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())
    
    messages = relationship("Message", back_populates="session", cascade="all, delete-orphan")


class Task(Base):
    """任务状态表"""
    __tablename__ = "tasks"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=func.gen_random_uuid())
    task_type = Column(String(50), nullable=False)
    status = Column(Enum(TaskStatusEnum), nullable=False, default=TaskStatusEnum.PENDING)
    progress_stage = Column(String(255), nullable=True)
    error_msg = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())
    
    messages = relationship("Message", back_populates="task")


class Message(Base):
    """消息记录表"""
    __tablename__ = "messages"
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    session_id = Column(UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True)
    msg_type = Column(String(20), nullable=False, default="text")
    is_deleted = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=func.now())
    
    session = relationship("Session", back_populates="messages")
    task = relationship("Task", back_populates="messages")


class Document(Base):
    """文档管理表"""
    __tablename__ = "documents"
    
    doc_id = Column(UUID(as_uuid=True), primary_key=True, default=func.gen_random_uuid())
    file_name = Column(Text, nullable=False)
    file_hash = Column(Text, nullable=False, unique=True)
    file_path = Column(Text, nullable=False)
    parsed_path = Column(Text, nullable=True)
    postfix = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=func.now())
    
    chunks = relationship("DocChunk", back_populates="document", cascade="all, delete-orphan")
    images = relationship("DocImage", back_populates="document", cascade="all, delete-orphan")


class DocChunk(Base):
    """文档分块表"""
    __tablename__ = "doc_chunks"
    
    chunk_id = Column(UUID(as_uuid=True), primary_key=True, default=func.gen_random_uuid())
    doc_id = Column(UUID(as_uuid=True), ForeignKey("documents.doc_id", ondelete="CASCADE"), nullable=False)
    parent_id = Column(UUID(as_uuid=True), ForeignKey("doc_chunks.chunk_id", ondelete="CASCADE"), nullable=True)
    content = Column(Text, nullable=False)
    embedding = Column(Vector(1536), nullable=True)
    chunk_level = Column(Integer, nullable=False, default=1)
    
    document = relationship("Document", back_populates="chunks")
    parent = relationship("DocChunk", remote_side=[chunk_id], backref="children")


class DocImage(Base):
    """图片表"""
    __tablename__ = "doc_images"
    
    img_anchor_id = Column(Text, primary_key=True)
    doc_id = Column(UUID(as_uuid=True), ForeignKey("documents.doc_id", ondelete="CASCADE"), nullable=False)
    img_path = Column(Text, nullable=False)
    summary = Column(Text, nullable=True)
    detail_desc = Column(Text, nullable=True)
    context_text = Column(Text, nullable=True)
    summary_vec = Column(Vector(1536), nullable=True)
    detail_vec = Column(Vector(1536), nullable=True)
    img_type = Column(Text, nullable=True)
    postfix = Column(Text, nullable=False)
    
    document = relationship("Document", back_populates="images")
