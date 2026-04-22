"""
Celery Worker Package
"""
# 从 src.tasks 导入（软链接到项目根目录的 tasks/）
from .tasks.celery_app import celery_app

__all__ = ["celery_app"]
