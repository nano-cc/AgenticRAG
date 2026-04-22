"""
消息管理接口
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from uuid import UUID
from pydantic import BaseModel, Field

from ..core.database import get_db

router = APIRouter(prefix="/messages", tags=["Messages"])


class MessageCreate(BaseModel):
    """创建消息请求"""
    session_id: UUID
    role: str = Field(..., pattern="^(user|assistant|system)$")
    content: str
    msg_type: str = Field(default="text", pattern="^(text|image|file)$")
    task_id: Optional[UUID] = None


class MessageResponse(BaseModel):
    """消息响应"""
    id: int
    session_id: UUID
    role: str
    content: str
    task_id: Optional[UUID]
    msg_type: str
    is_deleted: bool
    created_at: str

    class Config:
        from_attributes = True


@router.post("", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
def create_message(
    message_data: MessageCreate,
    db: Session = Depends(get_db),
):
    """
    创建消息
    
    Args:
        message_data: 消息数据
        db: 数据库会话
    
    Returns:
        创建的消息
    """
    # TODO: 实现创建消息逻辑
    raise HTTPException(status_code=501, detail="Not Implemented")


@router.get("", response_model=List[MessageResponse])
def list_messages(
    session_id: UUID,
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
) -> List:
    """
    获取消息列表 (按会话)
    
    Args:
        session_id: 会话 ID
        skip: 跳过数量
        limit: 返回数量限制
        db: 数据库会话
    
    Returns:
        消息列表
    """
    # TODO: 实现获取消息列表逻辑
    raise HTTPException(status_code=501, detail="Not Implemented")


@router.get("/{message_id}", response_model=MessageResponse)
def get_message(
    message_id: int,
    db: Session = Depends(get_db),
):
    """
    获取消息详情
    
    Args:
        message_id: 消息 ID
        db: 数据库会话
    
    Returns:
        消息详情
    """
    # TODO: 实现获取消息详情逻辑
    raise HTTPException(status_code=501, detail="Not Implemented")


@router.delete("/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_message(
    message_id: int,
    db: Session = Depends(get_db),
) -> None:
    """
    删除消息 (逻辑删除)
    
    Args:
        message_id: 消息 ID
        db: 数据库会话
    """
    # TODO: 实现删除消息逻辑
    raise HTTPException(status_code=501, detail="Not Implemented")
