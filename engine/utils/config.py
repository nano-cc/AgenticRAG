"""
数据库配置模块

集中管理 PostgreSQL 和 Elasticsearch 的配置信息
"""

from typing import Dict


# ==================== PostgreSQL 配置 ====================

POSTGRES_CONFIGS: Dict[str, Dict[str, str | int]] = {
    # 主数据库
    "default": {
        "host": "localhost",
        "port": 5432,
        "dbname": "pesticide_db",
        "user": "postgres_user",
        "password": "postgres_password_secure_2024",
    },
    # 测试数据库
    "test": {
        "host": "localhost",
        "port": 5432,
        "dbname": "pesticide_test_db",
        "user": "postgres_user",
        "password": "postgres_password_secure_2024",
    },
    # pg_jieba 测试配置 (Docker 容器端口 5434)
    "jieba_test": {
        "host": "localhost",
        "port": 5434,
        "dbname": "jieba_test_db",
        "user": "postgres",
        "password": "postgres",
    },
    # zhparser 测试配置 (Docker 容器端口 5433)
    "zhparser_test": {
        "host": "localhost",
        "port": 5433,
        "dbname": "zhparser_test_db",
        "user": "postgres",
        "password": "postgres",
    },
}


# ==================== Elasticsearch 配置 ====================

ES_CONFIG = {
    "host": "http://localhost:9200",
}


# ==================== 检索配置 ====================

# 默认返回结果数量
DEFAULT_TOP_K = 5

# Elasticsearch 索引名称
ES_CHUNK_INDEX = "doc_chunks"

# 图片检索配置
IMAGE_SEARCH_TABLE = "doc_images_context"  # 图片检索表名
RRF_K = 60  # RRF 融合常数
DEFAULT_IMAGE_TOP_K = 10  # 图片检索默认返回数量
