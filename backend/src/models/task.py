"""
任务状态模型 - Task 表
"""
from sqlalchemy import Column, String, DateTime, Enum
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
import enum

from ..core.database import Base


class TaskStatusEnum(str, enum.Enum):
    """任务状态枚举"""
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    REVOKED = "REVOKED"


class Task(Base):
    """任务状态表"""
    
    __tablename__ = "tasks"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=func.gen_random_uuid())
    task_type = Column(String(50), nullable=False, comment="任务类型：chat, ingest")
    status = Column(Enum(TaskStatusEnum), nullable=False, default=TaskStatusEnum.PENDING)
    progress_stage = Column(String(255), nullable=True, comment="当前执行阶段描述")
    error_msg = Column(String, nullable=True, comment="错误信息")
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now(), onupdate=func.now())
    
    # 关联关系
    messages = relationship("Message", back_populates="task")
    
    def __repr__(self) -> str:
        return f"<Task(id={self.id}, type='{self.task_type}', status='{self.status}')>"
