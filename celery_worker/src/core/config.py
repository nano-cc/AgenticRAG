"""
Celery Worker 配置
"""
from pydantic_settings import BaseSettings
from typing import Optional


class WorkerSettings(BaseSettings):
    """Worker 配置"""

    # 应用配置
    APP_NAME: str = "PesticideRAG Worker"
    DEBUG: bool = False

    # PostgreSQL 配置 (必需)
    POSTGRES_USER: str = "postgres_user"
    POSTGRES_PASSWORD: str = "postgres_password"
    POSTGRES_DB: str = "pesticide_db"
    POSTGRES_HOST: str = "postgres"
    POSTGRES_PORT: int = 5432

    # Redis 配置
    REDIS_HOST: str = "redis"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0

    # Elasticsearch 配置
    ELASTICSEARCH_URL: str = "http://elasticsearch:9200"

    # MinIO 配置
    MINIO_ENDPOINT: str = "minio:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_BUCKET: str = "documents"
    MINIO_USE_SSL: bool = False

    # OpenAI 配置
    OPENAI_API_KEY: str = ""
    OPENAI_API_BASE: Optional[str] = None

    # Embedding 配置
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_DIMENSION: int = 1536
    EMBEDDING_BATCH_SIZE: int = 20

    # LLM 配置
    FAST_MODEL: str = "gpt-4o-mini"
    GENERATION_MODEL: str = "gpt-4o"

    # Celery 配置
    CELERY_BROKER_URL: str = "redis://redis:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/0"

    @property
    def database_url(self) -> str:
        """构建数据库连接 URL"""
        return (
            f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def redis_url(self) -> str:
        """构建 Redis 连接 URL"""
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

    class Config:
        env_file = ".env"
        case_sensitive = True


worker_settings = WorkerSettings()
