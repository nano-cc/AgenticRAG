# 混合检索服务

本目录包含实现混合检索（向量检索 + 关键词检索）的服务模块。

## 文件结构

```
backend/src/services/
├── __init__.py
├── vector_search.py    # 向量检索服务 (PostgreSQL + pgvector)
├── keyword_search.py   # 关键词检索服务 (Elasticsearch)
└── embedding.py        # 嵌入向量生成服务 (OpenAI)
```

## 功能说明

### 1. 向量检索服务 (`vector_search.py`)

**功能**:
- 检索文档分块向量（语义检索）
- 检索图片向量（summary_vec + detail_vec）
- 父子文档结构：检索子文档，返回父文档块作为上下文

**主要方法**:
- `search_chunks()`: 检索文档分块
- `search_images()`: 检索图片
- `search_all()`: 混合检索（分块 + 图片）

**数据库表**:
- `doc_chunks`: 文档分块表（含 embedding 字段）
- `doc_images`: 图片表（含 summary_vec, detail_vec 字段）

### 2. 关键词检索服务 (`keyword_search.py`)

**功能**:
- 检索文档分块关键词
- 检索图片关键词（summary + detail_desc + context_text）
- 支持批量索引和删除

**主要方法**:
- `search_chunks()`: 检索文档分块
- `search_images()`: 检索图片
- `search_all()`: 混合检索
- `index_chunk()`: 索引单个分块
- `bulk_index_chunks()`: 批量索引分块
- `delete_chunk()`: 删除分块索引

**Elasticsearch 索引**:
- `doc_chunks`: 文档分块索引
- `doc_images`: 图片索引

### 3. 嵌入向量生成服务 (`embedding.py`)

**功能**:
- 生成文本的嵌入向量
- 批量生成嵌入向量

**主要方法**:
- `get_embedding()`: 生成单个向量
- `get_embeddings_batch()`: 批量生成向量

## 使用示例

### 向量检索

```python
from backend.src.services.embedding import EmbeddingService
from backend.src.services.vector_search import VectorSearchService
from backend.src.core.config import settings
from backend.src.core.database import async_session_maker

# 初始化嵌入服务
embedding_service = EmbeddingService(
    api_key=settings.OPENAI_API_KEY,
    api_base=settings.OPENAI_API_BASE,
    model=settings.EMBEDDING_MODEL
)

# 生成查询向量
query = "如何使用农药进行病虫害防治？"
query_embedding = await embedding_service.get_embedding(query)

# 创建数据库会话
async with async_session_maker() as db_session:
    # 初始化向量检索服务
    vector_service = VectorSearchService(db_session)
    
    # 执行检索
    results = await vector_service.search_all(
        query_embedding=query_embedding,
        top_k=5,
        threshold=settings.MATCH_THRESHOLD
    )
```

### 关键词检索

```python
from backend.src.services.keyword_search import KeywordSearchService
from backend.src.core.config import settings

# 初始化关键词检索服务
keyword_service = KeywordSearchService(settings.ELASTICSEARCH_URL)

# 执行检索
query = "农药 病虫害 防治"
results = await keyword_service.search_all(
    query=query,
    top_k=5,
    min_score=1.0
)

# 关闭连接
await keyword_service.close()
```

### 混合检索

```python
from engine.graph import _merge_results

# 向量检索
vector_results = await vector_service.search_all(query_embedding, top_k=5)

# 关键词检索
keyword_results = await keyword_service.search_all(query, top_k=5)

# 合并结果（去重 + 排序）
hybrid_results = _merge_results(vector_results, keyword_results)
```

### 索引数据

```python
from backend.src.services.keyword_search import KeywordSearchService

keyword_service = KeywordSearchService(settings.ELASTICSEARCH_URL)

# 索引文档分块
chunk_data = {
    "chunk_id": "chunk-001",
    "doc_id": "doc-001",
    "parent_id": None,
    "content": "农药使用方法：按照说明书的剂量使用。",
    "chunk_level": 0
}
await keyword_service.index_chunk(chunk_data)

# 批量索引
chunks_batch = [...]
count = await keyword_service.bulk_index_chunks(chunks_batch)

# 关闭连接
await keyword_service.close()
```

## 初始化 Elasticsearch 索引

运行初始化脚本创建 Elasticsearch 索引：

```bash
python -m backend.src.scripts.init_elasticsearch
```

## 数据库表设计

### doc_chunks 表

| 字段         | 类型              | 说明                             |
| ------------ | ----------------- | -------------------------------- |
| chunk_id     | UUID              | 主键                             |
| doc_id       | UUID              | 文档ID（外键）                   |
| parent_id    | UUID              | 父块ID                           |
| content      | TEXT              | 文本内容                         |
| embedding    | VECTOR(1536)      | 向量（仅子块需要）               |
| chunk_level  | INTEGER           | 0: 父块, 1: 子块（检索单元）     |

### doc_images 表

| 字段           | 类型          | 说明                            |
| -------------- | ------------- | ------------------------------- |
| img_anchor_id  | TEXT          | 主键                            |
| doc_id         | UUID          | 文档ID（外键）                  |
| img_path       | TEXT          | MinIO存储路径                   |
| summary        | TEXT          | VLM一句话概述                   |
| detail_desc    | TEXT          | VLM详细描述                     |
| context_text   | TEXT          | 原始MD上下文                    |
| summary_vec    | VECTOR(1536)  | 概述向量                        |
| detail_vec     | VECTOR(1536)  | 细节向量                        |
| img_type       | TEXT          | 图片类型（chart, photo, table） |

## 检索策略

### 向量检索
- 使用余弦相似度计算
- 默认相似度阈值: 0.4
- 返回父文档块作为上下文

### 关键词检索
- 使用 Elasticsearch 的 bool 查询
- 支持短语匹配（boost 3.0）
- 支持精确匹配（boost 2.0）
- 支持通配符匹配（boost 0.5）
- 默认最小分数: 1.0

### 混合检索
- 合并向量检索和关键词检索结果
- 按分数降序排序
- 去重（基于内容）
- 默认返回前10条结果

## 配置参数

在 `backend/src/core/config.py` 中配置：

```python
# PostgreSQL 配置
POSTGRES_HOST = "postgres"
POSTGRES_PORT = 5432
POSTGRES_DB = "bedtimenews"
POSTGRES_USER = "your_username"
POSTGRES_PASSWORD = "your_password"

# Elasticsearch 配置
ELASTICSEARCH_URL = "http://elasticsearch:9200"

# Embedding 配置
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSION = 1536
EMBEDDING_BATCH_SIZE = 20

# 向量检索配置
MATCH_THRESHOLD = 0.4

# OpenAI 配置
OPENAI_API_KEY = "your_api_key"
OPENAI_API_BASE = None  # 可选
```

## 运行示例

查看完整示例：

```bash
python -m backend.src.examples.search_example
```

## 注意事项

1. **父子文档结构**:
   - 向量检索只检索 `chunk_level=1` 的子文档
   - 返回时获取其父文档块（`chunk_level=0`）作为上下文

2. **多模态 RAG**:
   - 图片通过 VLM 生成描述文本
   - 支持基于图片描述的向量检索和关键词检索

3. **连接管理**:
   - PostgreSQL 使用 SQLAlchemy 异步会话
   - Elasticsearch 使用 AsyncElasticsearch 客户端
   - 使用后记得关闭 Elasticsearch 连接

4. **性能优化**:
   - 批量索引使用 `async_bulk`
   - 嵌入向量生成支持批处理
   - 检索结果限制数量避免超时

## 依赖项

- `sqlalchemy`: 数据库ORM
- `pgvector`: PostgreSQL向量扩展
- `elasticsearch`: Elasticsearch Python客户端
- `openai`: OpenAI API客户端
