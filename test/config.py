# 数据库配置文件
# 请根据您的实际情况修改以下配置

# PostgreSQL 配置
POSTGRES_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "pesticide_test_db",
    "user": "postgres_user",
    "password": "postgres_password_secure_2024",  # 请修改为实际密码
}

# Elasticsearch 配置
ES_CONFIG = {"host": "http://localhost:9200", "index_name": "doc_chunks"}

# 文件路径配置
JSON_PATH = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/test/doc_chunks.json"
