"""
文件处理模块配置
"""

import os
from typing import Optional


class FileProcessorConfig:
    # 文件处理配置
    MAX_FILE_SIZE: int = 100 * 1024 * 1024  # 100MB
    SUPPORTED_TEXT_FORMATS: list = [".txt", ".md", ".markdown", ".docx"]
    SUPPORTED_IMAGE_FORMATS: list = [".jpg", ".jpeg", ".png", ".gif", ".bmp"]
    SUPPORTED_PDF_FORMATS: list = [".pdf"]

    # 切片配置
    TXT_CHUNK_SIZE: int = 1000  # txt字符切片大小
    TXT_CHUNK_OVERLAP: int = 100  # 切片重叠
    MD_HEADER_LEVELS: list = [1, 2, 3]  # markdown标题层级
    MD_MAX_CHUNK_SIZE: int = 2000  # markdown最大切片
    DOCX_CHUNK_SIZE: int = 1500  # docx字符切片大小

    # 图片处理配置
    IMAGE_CONTEXT_CHARS: int = 2000  # 图片上下文最大字符数
    VLM_TIMEOUT: int = 90  # VLM超时时间
    VLM_MAX_RETRIES: int = 5  # VLM最大重试次数

    # MinerU配置
    MINERU_API_URL: str = "http://mineru:8000"
    MINERU_API_KEY: Optional[str] = None
    MINERU_TIMEOUT: int = 300  # MinerU处理超时
    MINERU_MOCK_DIR: str = (
        "/mnt/Data/projs/AgentProjs/bedtimenews-agent/data/农药制剂与加工"
    )

    # 存储配置
    MINIO_ENDPOINT: str = "minio:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin_secure_2024"
    MINIO_BUCKET: str = "documents"
    MINIO_USE_SSL: bool = False

    ES_CHUNK_INDEX: str = "doc_chunks"
    ES_IMAGE_INDEX: str = "doc_images"

    # Embedding配置
    EMBEDDING_MODEL: str = "doubao-embedding-vision-251215"
    EMBEDDING_DIMENSION: int = 1536  # 向量维度
    EMBEDDING_BATCH_SIZE: int = 20  # 批量大小
    EMBEDDING_TIMEOUT: int = 60  # 超时时间

    # LLM配置（用于VLM）
    OPENAI_API_KEY: str = "d14bd847-01f2-420e-b85d-57ac070d76f5"
    OPENAI_API_BASE: str = "https://ark.cn-beijing.volces.com/api/v3"
    VLM_MODEL: str = "gpt-4o"

    # 数据库配置
    DATABASE_URL: str = "postgresql://postgres_user:postgres_password_secure_2024@postgres:5432/pesticide_db"

    def __init__(self):
        self._load_from_env()

    def _load_from_env(self):
        """从环境变量加载配置"""
        env_file = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/.env"

        if os.path.exists(env_file):
            with open(env_file, "r") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key, value = line.split("=", 1)
                        key = key.strip()
                        value = value.strip()

                        if hasattr(self, key):
                            attr_type = type(getattr(self, key))
                            if attr_type == bool:
                                value = value.lower() in ("true", "1", "yes")
                            elif attr_type == int:
                                value = int(value)

                            setattr(self, key, value)


settings = FileProcessorConfig()
