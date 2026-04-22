"""
Celery 应用配置 - 用于 Backend 和 Celery Worker

这个文件是统一的 Celery 配置，Backend 和 Worker 都使用它。
通过软链接，两个容器共享同一份配置。
"""
from celery import Celery
from celery.schedules import crontab
import os

# 动态导入配置（Backend 和 Worker 使用不同的配置模块）


def get_celery_config():
    """获取 Celery 配置"""
    # 尝试从环境变量读取（Docker 容器内）
    broker_url = os.environ.get('CELERY_BROKER_URL')
    result_backend = os.environ.get('CELERY_RESULT_BACKEND')

    if broker_url and result_backend:
        return broker_url, result_backend

    # 尝试从 Backend 配置导入（容器内：src.core.config）
    try:
        from src.core.config import settings
        return settings.CELERY_BROKER_URL, settings.CELERY_RESULT_BACKEND
    except (ImportError, ValueError, AttributeError):
        pass

    # 尝试从 Celery Worker 配置导入（容器内：src.core.config）
    try:
        from src.core.config import worker_settings
        return worker_settings.CELERY_BROKER_URL, worker_settings.CELERY_RESULT_BACKEND
    except (ImportError, ValueError, AttributeError):
        pass

    # 默认配置
    return 'redis://redis:6379/0', 'redis://redis:6379/0'


CELERY_BROKER_URL, CELERY_RESULT_BACKEND = get_celery_config()

# 创建 Celery 应用
celery_app = Celery(
    "pesticideRAG",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND,
    include=[
        "src.tasks.chat_tasks",
        "src.tasks.ingest_tasks",
        "src.tasks.test_tasks",
    ],
)

# Celery 配置
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    result_expires=60,
    task_acks_late=True,
    task_reject_on_worker_or_lost=True,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=100,
    task_routes={
        "src.tasks.chat_tasks.*": {"queue": "chat"},
        "src.tasks.ingest_tasks.*": {"queue": "ingest"},
    },
)
