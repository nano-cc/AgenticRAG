# engine/utils 数据库工具模块

封装 PostgreSQL 和 Elasticsearch 客户端，提供统一的检索接口。

## 目录结构

```
engine/utils/
├── __init__.py          # 模块入口，导出公共接口
├── config.py            # 配置管理
├── models.py            # SearchResult, DocSearchResult, ImageSearchResult
├── es_client.py         # Elasticsearch 客户端
├── postgres_client.py   # PostgreSQL 客户端
└── README.md            # 本文档
```

## 快速开始

### 1. 导入模块

```python
from engine.utils import (
    ESClient,
    PostgresClient,
    DocSearchResult,
    ImageSearchResult,
)
```

### 2. Elasticsearch 关键词检索

```python
# 创建客户端
es = ESClient()
es.connect()

# 执行检索
results = es.search("农药制剂的加工方法", top_k=10)

# 处理结果
for r in results:
    print(f"ID: {r.chunk_id}")
    print(f"内容：{r.content[:100]}...")
    print(f"相似度：{r.score:.4f}")

es.close()
```

### 3. PostgreSQL 向量检索

#### 检索文档表 (doc_chunks)

```python
# 创建客户端
pg = PostgresClient()
pg.connect()

# 准备查询向量 (1536 维)
embedding = [0.1] * 1536  # 替换为实际的 embedding

# 执行检索
results = pg.search_chunks(embedding, top_k=5)

# 处理结果 (DocSearchResult 类型)
for r in results:
    print(f"ID: {r.chunk_id}")
    print(f"内容：{r.content[:100]}...")
    print(f"相似度：{r.score:.4f}")

pg.close()
```

#### 检索图片表 (doc_images_context)

```python
# 准备查询向量 (2048 维)
embedding = [0.1] * 2048  # 替换为实际的 embedding

# 使用 summary 向量检索
results = pg.search_images_context(
    embedding, 
    top_k=5, 
    vec_type="summary"  # 或 "detail"
)

# 处理结果 (ImageSearchResult 类型)
for r in results:
    print(f"ID: {r.img_anchor_id}")
    print(f"图片路径：{r.img_path}")
    print(f"章节标题：{r.section_title}")
    print(f"概述：{r.summary[:50]}...")
    print(f"相似度：{r.score:.4f}")
```

#### 检索图片表 (doc_images_direct)

```python
results = pg.search_images_direct(
    embedding, 
    top_k=5, 
    vec_type="summary"  # 或 "detail"
)
```

## API 参考

### ESClient

#### `__init__(es_config: dict = None, index_name: str = "doc_chunks")`
初始化 ES 客户端。

#### `connect() -> bool`
建立 Elasticsearch 连接。

#### `close()`
关闭连接。

#### `search(query_text: str, top_k: int = 5) -> List[DocSearchResult]`
执行关键词全文检索。

**返回:** `List[DocSearchResult]`

---

### PostgresClient

#### `__init__(db_config: dict = None)`
初始化 PostgreSQL 客户端。

#### `connect() -> bool`
建立 PostgreSQL 连接。

#### `close()`
关闭连接。

#### `search_chunks(embedding: List[float], top_k: int = 5) -> List[DocSearchResult]`
检索 doc_chunks 表（使用 embedding 字段，1536 维）。

**返回:** `List[DocSearchResult]`

#### `search_images_context(embedding: List[float], top_k: int = 5, vec_type: str = "summary") -> List[ImageSearchResult]`
检索 doc_images_context 表（使用 summary_vec/detail_vec 字段，2048 维）。

**返回:** `List[ImageSearchResult]`

#### `search_images_direct(embedding: List[float], top_k: int = 5, vec_type: str = "summary") -> List[ImageSearchResult]`
检索 doc_images_direct 表（使用 summary_vec/detail_vec 字段，2048 维）。

**返回:** `List[ImageSearchResult]`

---

### 数据模型

#### `SearchResult` (基类)
检索结果基类，只包含 `score` 字段。

#### `DocSearchResult` (继承 SearchResult)
文档检索结果，用于 doc_chunks 表。

**属性:**
- `chunk_id: str` - 文档块 UUID
- `content: str` - 文本内容
- `score: float` - 相似度分数 (0-1)

**方法:**
- `to_dict() -> dict` - 转换为字典
- `from_dict(data: dict) -> DocSearchResult` - 从字典创建

#### `ImageSearchResult` (继承 SearchResult)
图片检索结果，用于 doc_images_context / doc_images_direct 表。

**属性:**
- `img_anchor_id: str` - 图片锚点 ID
- `img_path: str` - 图片存储路径
- `section_title: Optional[str]` - 章节标题
- `summary: Optional[str]` - 图片概述
- `detail_desc: Optional[str]` - 图片详情
- `context: Optional[str]` - 上下文文本 (仅 context 表)
- `img_type: Optional[str]` - 图片类型

**计算属性:**
- `content` - 获取概述 + 详情
- `full_content` - 获取完整内容（含上下文）

**方法:**
- `to_dict() -> dict` - 转换为字典
- `from_dict(data: dict) -> ImageSearchResult` - 从字典创建

---

### 配置

#### `POSTGRES_CONFIGS`
PostgreSQL 配置字典：
```python
{
    "default": {...},  # 主数据库
    "test": {...},     # 测试数据库
    "jieba_test": {...},
    "zhparser_test": {...},
}
```

#### `ES_CONFIG`
Elasticsearch 配置：
```python
{"host": "http://localhost:9200"}
```

## 数据库表说明

### doc_chunks 表
| 字段 | 类型 | 说明 |
|------|------|------|
| chunk_id | UUID | 主键 |
| content | TEXT | 文本内容 |
| embedding | vector(1536) | 向量 |
| chunk_level | INTEGER | 0=父块，1=子块 |

### doc_images_context 表
| 字段 | 类型 | 说明 |
|------|------|------|
| id | SERIAL | 主键 |
| img_anchor_id | TEXT | 图片锚点 ID (唯一) |
| img_path | TEXT | 图片存储路径 |
| section_title | TEXT | 章节标题 |
| summary | TEXT | 图片概述 (VLM 生成) |
| detail_desc | TEXT | 图片详情 (VLM 生成) |
| context | TEXT | 图片上下文文本 |
| summary_vec | vector(2048) | 概述向量 |
| detail_vec | vector(2048) | 详情向量 |
| img_type | TEXT | 图片类型 |

### doc_images_direct 表
| 字段 | 类型 | 说明 |
|------|------|------|
| id | SERIAL | 主键 |
| img_anchor_id | TEXT | 图片锚点 ID (唯一) |
| img_path | TEXT | 图片存储路径 |
| section_title | TEXT | 章节标题 |
| summary | TEXT | 图片概述 |
| detail_desc | TEXT | 图片详情 |
| summary_vec | vector(2048) | 概述向量 |
| detail_vec | vector(2048) | 详情向量 |
| img_type | TEXT | 图片类型 |

## 分数计算

### PostgreSQL 向量检索
使用余弦距离 `<=>` 计算，转换为相似度分数：
```
score = 1 - (distance / 2)
```
范围：0-1，1 表示完全相同。

### Elasticsearch 关键词检索
使用 ES 的 `_score`，通过 sigmoid 函数归一化：
```
score = 1 / (1 + (2.5 ** -score))
```
范围：0-1，越高越相似。

## 错误处理

```python
from engine.utils import ESClient, PostgresClient

es = ESClient()
if not es.connect():
    print("ES 连接失败")
    # 处理错误

try:
    results = es.search("查询文本")
except RuntimeError as e:
    print(f"检索失败：{e}")
finally:
    es.close()
```

## 依赖

- `psycopg2-binary` - PostgreSQL 驱动
- `elasticsearch` - Elasticsearch 客户端

安装依赖：
```bash
.venv/bin/pip install psycopg2-binary elasticsearch
```
