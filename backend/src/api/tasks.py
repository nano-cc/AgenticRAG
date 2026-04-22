"""
任务状态接口
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional
from uuid import UUID
from pydantic import BaseModel

from ..core.database import get_db

router = APIRouter(prefix="/tasks", tags=["Tasks"])


class TaskResponse(BaseModel):
    """任务响应"""
    id: UUID
    task_type: str
    status: str
    progress_stage: Optional[str]
    error_msg: Optional[str]
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(
    task_id: UUID,
    db: Session = Depends(get_db),
):
    """
    获取任务状态
    
    Args:
        task_id: 任务 ID
        db: 数据库会话
    
    Returns:
        任务状态
    """
    # TODO: 实现获取任务状态逻辑
    raise HTTPException(status_code=501, detail="Not Implemented")


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: UUID,
    db: Session = Depends(get_db),
) -> None:
    """
    删除任务记录
    
    Args:
        task_id: 任务 ID
        db: 数据库会话
    """
    # TODO: 实现删除任务记录逻辑
    raise HTTPException(status_code=501, detail="Not Implemented")
