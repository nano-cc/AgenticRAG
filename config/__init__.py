"""
全局配置模块

包含:
- Redis Stream 配置
- 消息格式定义
- LLM 默认参数
- 其他常量
"""
import os


# ==================== Redis Stream 配置 ====================

# Stream 前缀
STREAM_PREFIX = {
    "chat": "chat_stream",        # 聊天任务
    "ingest": "ingest_stream",    # 文档处理任务
    "test": "test_stream",        # 测试任务
}

# Stream Key 模板
def get_stream_key(task_type: str, task_id: str) -> str:
    """
    获取 Stream Key
    
    Args:
        task_type: 任务类型 (chat, ingest, test)
        task_id: 任务 ID
    
    Returns:
        Stream Key
    """
    prefix = STREAM_PREFIX.get(task_type, "default_stream")
    return f"{prefix}:{task_id}"


# ==================== 消息格式定义 ====================

# 消息类型
MESSAGE_TYPE = {
    "token": "token",              # LLM token
    "step": "step",                # 步骤信息
    "error": "error",              # 错误信息
    "complete": "complete",        # 完成
    "started": "started",          # 开始
}


def create_message(type: str, content: str, **kwargs) -> dict:
    """
    创建消息
    
    Args:
        type: 消息类型
        content: 消息内容
        **kwargs: 额外字段
    
    Returns:
        消息字典
    """
    message = {
        "type": type,
        "content": content,
    }
    message.update(kwargs)
    return message


# ==================== LLM 默认参数 ====================

# OpenAI 配置
LLM_CONFIG = {
    "api_key": os.environ.get("OPENAI_API_KEY", ""),
    "api_base": os.environ.get("OPENAI_API_BASE", "https://api.openai.com/v1"),
    "model": os.environ.get("GENERATION_MODEL", "gpt-4o-mini"),
    "temperature": 0.7,
    "streaming": True,
    "max_tokens": 2048,
}

# Embedding 配置
EMBEDDING_CONFIG = {
    "model": os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small"),
    "dimension": 1536,
    "batch_size": 20,
}


# ==================== Celery 配置 ====================

CELERY_CONFIG = {
    "broker_url": os.environ.get("CELERY_BROKER_URL", "redis://redis:6379/0"),
    "result_backend": os.environ.get("CELERY_RESULT_BACKEND", "redis://redis:6379/0"),
    "task_serializer": "json",
    "result_serializer": "json",
    "accept_content": ["json"],
    "timezone": "Asia/Shanghai",
    "enable_utc": True,
    "result_expires": 3600,  # 1 小时
}


# ==================== 数据库配置 ====================

DATABASE_CONFIG = {
    "pool_size": 10,
    "max_overflow": 20,
    "pool_pre_ping": True,
    "echo": False,
}


# ==================== 任务状态 ====================

TASK_STATUS = {
    "pending": "PENDING",
    "running": "RUNNING",
    "success": "SUCCESS",
    "failure": "FAILURE",
    "revoked": "REVOKED",
}


# ==================== 流式输出配置 ====================

STREAM_CONFIG = {
    "wait_interval": 0.1,  # 轮询间隔（秒）
    "max_wait": 120,       # 最大等待时间（秒）
    "chunk_size": 1,       # 每次推送的 token 数量
}
