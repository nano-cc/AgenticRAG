"""
健康检查接口
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import Dict

from ..core.database import get_db

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("")
@router.get("/")
def health_check() -> Dict[str, str]:
    """健康检查"""
    return {"status": "healthy"}


@router.get("/db")
def db_health_check(db: Session = Depends(get_db)) -> Dict[str, str]:
    """数据库健康检查"""
    try:
        db.execute("SELECT 1")
        return {"status": "healthy", "database": "connected"}
    except Exception as e:
        return {"status": "unhealthy", "database": "disconnected", "error": str(e)}
