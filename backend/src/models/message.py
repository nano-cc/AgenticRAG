"""
消息记录模型 - Message 表
"""
from sqlalchemy import Column, String, DateTime, Boolean, ForeignKey, BigInteger, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from ..core.database import Base


class Message(Base):
    """消息记录表"""
    
    __tablename__ = "messages"
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    session_id = Column(UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(20), nullable=False)  # user, assistant, system
    content = Column(Text, nullable=False)
    task_id = Column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True)
    msg_type = Column(String(20), nullable=False, default="text")  # text, image, file
    is_deleted = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=func.now())
    
    # 关联关系
    session = relationship("Session", back_populates="messages")
    task = relationship("Task", back_populates="messages")
    
    def __repr__(self) -> str:
        return f"<Message(id={self.id}, session_id={self.session_id}, role='{self.role}')>"
