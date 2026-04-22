# 文档上传处理功能

## 功能概述

文档上传处理功能实现了完整的文档管理流程，包括文件上传、去重、MinIO存储、数据库记录和异步处理。

## 架构设计

### 组件构成

```
┌─────────────┐      ┌─────────────┐      ┌─────────────┐
│   Frontend  │──────▶│   Backend   │──────▶│   MinIO     │
│  (Chainlit) │      │   (FastAPI)  │      │  (Storage)  │
└─────────────┘      └─────────────┘      └─────────────┘
                            │                      │
                            ▼                      ▼
                      ┌─────────────┐      ┌─────────────┐
                      │ PostgreSQL  │      │  Celery     │
                      │   + pgvector│      │   Worker    │
                      └─────────────┘      └─────────────┘
                                                   │
                                                   ▼
                                            ┌─────────────┐
                                            │Elasticsearch│
                                            └─────────────┘
```

## 处理流程

### 1. 文档上传流程

```mermaid
sequenceDiagram
    participant User as 用户
    participant Frontend as Chainlit前端
    participant Backend as FastAPI后端
    participant MinIO as MinIO存储
    participant DB as PostgreSQL
    participant Celery as Celery Worker

    User->>Frontend: 上传文件
    Frontend->>Backend: POST /documents/upload
    Backend->>Backend: 1. 验证文件类型
    Backend->>Backend: 2. 计算文件hash
    Backend->>DB: 3. 查询是否已存在
    alt 文件已存在
        DB-->>Backend: 返回已有文档
        Backend-->>Frontend: 返回文档信息
    else 新文件
        Backend->>MinIO: 4. 保存文件
        MinIO-->>Backend: 返回路径
        Backend->>DB: 5. 创建文档记录
        DB-->>Backend: 返回doc_id
        Backend->>Celery: 6. 提交异步任务
        Backend-->>Frontend: 返回文档信息
        Celery->>Celery: 7. 异步处理文档
    end
```

### 2. MinIO 存储结构

```
documents/
└── {file_hash}/              # 文件hash作为根目录
    ├── origin/                # 原始文件目录
    │   └── origin.{postfix}  # 原始文件
    ├── parsed/                # 解析后文件目录
    │   └── parsed.md         # MinerU解析后的Markdown
    └── images/                # 图片目录
        └── IMG_{id}.{postfix} # 图片文件
```

### 3. 异步处理任务流程

```mermaid
graph TB
    Start([开始]) --> Download[从MinIO下载原始文件]
    Download --> MinerU[调用MinerU解析]
    MinerU --> Extract[提取图片]
    Extract --> VLM[V[LM生成图片描述]
    VLM --> SaveMinIO[保存到MinIO]
    SaveMinIO --> Chunk[文档分块]
    Chunk --> Embedding[生成嵌入向量]
    Embedding --> DB[保存到数据库]
    DB -->[ES[索引到Elasticsearch]
    ES --> End([结束])
    
    style Download fill:#3498db
    style MinerU fill:#e74c3c
    style VLM fill:#f39c12
    style Chunk fill:#9b59b6
    style Embedding fill:#1abc9c
    style ES fill:#e67e22
```

## API 接口

### 1. 上传文档

**接口**: `POST /documents/upload`

**请求**:
- Content-Type: `multipart/form-data`
- Body: 文件数据

**响应**:
```json
{
  "doc_id": "550e8400-e29b-41d4-a716-446655440000",
  "file_name": "农药手册.pdf",
  "file_hash": "a1b2c3d4e5f6...",
  "file_path": "documents/a1b2c3d4e5f6.../origin/origin.pdf",
  "parsed_path": null,
  "postfix": "pdf",
  "created_at": "2025-01-01T00:00:00Z"
}
```

**特殊处理**:
- 如果文件已存在（hash相同），直接返回已有文档信息
- 文件存储到MinIO: `{file_hash}/origin/origin.{postfix}`
- 自动触发Celery异步处理任务

### 2. 获取文档列表

**接口**: `GET /documents?skip=0&limit=20`

**响应**:
```json
[
  {
    "doc_id": "550e8400-e29b-41d4-a716-446655440000",
    "file_name": "农药手册.pdf",
    "file_hash": "a1b2c3d4e5f6...",
    "file_path": "documents/a1b2c3d4e5f6.../origin/origin.pdf",
    "parsed_path": "documents/a1b2c3d4e5f6.../parsed/parsed.md",
    "postfix": "pdf",
    "created_at": "2025-01-01T00:00:00Z"
  }
]
```

### 3. 获取文档详情

**接口**: `GET /documents/{doc_id}`

**响应**: 同上传文档响应格式

### 4. 删除文档

**接口**: `DELETE /documents/{doc_id}`

**响应**: 204 No Content

**级联删除**:
- 从MinIO删除文件（包括原始文件、解析文件、图片）
- 从PostgreSQL删除文档记录（级联删除chunks和images）

### 5. 获取文档分块

**接口**: `GET /documents/{doc_id}/chunks`

**响应**:
```json
[
  {
    "chunk_id": "550e8400-e29b-41d4-a716-446655440000",
    "doc_id": "550e8400-e29b-41d4-a716-446655440000",
    "parent_id": null,
    "content": "文档内容...",
    "chunk_level": 0,
    "has_embedding": true
  }
]
```

### 6. 获取文档图片

**接口**: `GET /documents/{doc_id}/images`

**响应**:
```json
[
  {
    "img_anchor_id": "IMG_001",
    "doc_id": "550e8400-e29b-41d4-a716-446655440000",
    "img_path": "documents/hash/images/IMG_001.jpg",
    "summary": "图片概述",
    "detail_desc": "图片详细描述",
    "context_text": "上下文信息",
    "img_type": "chart",
    "postfix": "jpg",
    "has_embedding": true
  }
]
```

## Celery 任务

### 1. process_document_task

**任务名**: `process_document_task`

**参数**:
```python
{
    "doc_id": "文档ID",
    "minio_path": "MinIO文件路径",
    "file_name": "文件名",
    "file_hash": "文件hash",
    "postfix": "文件后缀"
}
```

**处理流程**:
1. 从MinIO下载原始文件
2. 调用MinerU解析文档，生成Markdown
3. 提取图片，处理图片（VLM生成描述）
4. 保存Markdown和图片到MinIO
5. 对Markdown进行分块
6. 生成嵌入向量并保存到数据库
7. 索引到Elasticsearch

**当前状态**: 框架已实现，具体处理逻辑待完成

### 2. process_image_task

**任务名**: `process_image_task`

**参数**:
```python
{
    "img_path": "图片路径",
    "doc_id": "文档ID",
    "img_anchor_id": "图片锚点ID"
}
```

**处理流程**:
1. 从MinIO下载图片
2. 调用VLM生成图片描述（summary + detail_desc）
3. 生成嵌入向量
4. 更新数据库
5. 索引到Elasticsearch

**当前状态**: 框架已实现，具体处理逻辑待完成

### 3. chunk_document_task

**任务名**: `chunk_document_task`

**参数**:
```python
{
    "doc_id": "文档ID",
    "markdown_content": "Markdown内容"
}
```

**处理流程**:
1. 对Markdown内容进行语义分块
2. 生成父子文档结构
3. 为子文档生成嵌入向量
4. 保存到数据库
5. 索引到Elasticsearch

**当前状态**: 框架已实现，具体处理逻辑待完成

## 数据库表设计

### documents 表

|文档字段 | 类型 | 说明 |
|----------|------|------|
| doc_id | UUID | 主键 |
| file_name | TEXT | 原始文件名 |
| file_hash | TEXT | 文件hash（唯一索引） |
| file_path | TEXT | MinIO存储路径 |
| parsed_path | TEXT | MinerU解析后的Markdown路径 |
| postfix | TEXT | 文件后缀 |
| created_at | TIMESTAMP | 创建时间 |

### doc_chunks 表

|字段 | 类型 | 说明 |
|------|------|------|
| chunk_id | UUID | 主键 |
| doc_id | UUID | 文档ID（外键） |
| parent_id | UUID | 父块ID（外键） |
| content | TEXT | 文本内容 |
| embedding | VECTOR(1536) | 向量（仅子块） |
| chunk_level | INTEGER | 0: 父块, 1: 子块 |

### doc_images 表

|字段 | 类型 | 说明 |
|------|------|------|
| img_anchor_id | TEXT | 主键 |
| doc_id | UUID | 文档ID（外键） |
| img_path | TEXT | MinIO存储路径 |
| summary | TEXT | VLM一句话概述 |
| detail_desc | TEXT | VLM详细描述 |
| context_text | TEXT | 原始MD上下文 |
| summary_vec | VECTOR(1536) | 概述向量 |
| detail_vec | VECTOR(1536) | 细节向量 |
| img_type | TEXT | 图片类型 |
| postfix | TEXT | 文件后缀 |

## 文件类型支持

### 支持的文件类型

- **文档**: `.pdf`, `.docx`, `.txt`, `.md`
- **图片**: `.png`, `.jpg`, `.jpeg`, `.gif`

### Content-Type 映射

| 文件后缀 | Content-Type |
|----------|--------------|
| .pdf | application/pdf |
| .txt | text/plain |
| .md | text/markdown |
| .png | image/png |
| .jpg | image/jpeg |
| .jpeg | image/jpeg |
| .gif | image/gif |

## 使用示例

### 使用 curl 上传文档

```bash
curl -X POST "http://localhost:8000/documents/upload" \
  -H "accept: application/json" \
  -F "file=@/path/to/document.pdf"
```

### 使用 Python 上传文档

```python
import requests

with open("document.pdf", "rb") as f:
    response = requests.post(
        "http://localhost:8000/documents/upload",
        files={"file": f}
    )
    document_info = response.json()
    print(f"文档ID: {document_info['doc_id']}")
```

### 获取文档列表

```python
response = requests.get("http://localhost:8000/documents")
documents = response.json()
for doc in documents:
    print(f"{doc['file_name']} - {doc['created_at']}")
```

### 删除文档

```python
doc_id = "550e8400-e29b-41d4-a716-446655440000"
response = requests.delete(f"http://localhost:8000/documents/{doc_id}")
```

## 错误处理

### 错误码说明

| 状态码 | 说明 |
|--------|------|
| 400 | 请求参数错误（如：文件类型不支持） |
| 404 | 文档不存在 |
| 501 | 功能未实现 |

### 错误响应示例

```json
{
  "detail": "不支持的文件类型，仅支持: .pdf, .docx, .txt, .md, .png, .jpg, .jpeg, .gif"
}
```

## 配置依赖

### 环境变量

```bash
# PostgreSQL
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
POSTGRES_DB=bedtimenews
POSTGRES_USER=your_username
POSTGRES_PASSWORD=your_password

# MinIO
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=your_access_key
MINIO_SECRET_KEY=your_secret_key
MINIO_BUCKET=documents

# Celery
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/0
```

## 待实现功能

### Celery 任务具体实现

以下任务的具体处理逻辑待实现：

1. **process_document_task**:
   - [ ] 集成MinerU API
   - [ ] 实现图片提取
   - [ ] 集成VLM
   - [ ] 实现文档分块策略
   - [ ] 批量生成嵌入向量
   - [ ] 索引到Elasticsearch

2. **process_image_task**:
   - [ ] 集成VLM
   - [ ] 生成图片描述
   - [ ] 生成嵌入向量
   - [ ] 更新数据库
   - [ ] 索引到Elasticsearch

3. **chunk_document_task**:
   - [ ] 实现语义分块
   - [ ] 生成父子结构
   - [ ] 批量生成向量
   - [ ] 保存到数据库
   - [ ] 索引到Elasticsearch

## 注意事项

1. **文件去重**:
   - 使用SHA256计算文件hash
   - hash相同的文件直接返回已有文档

2. **MinIO路径**:
   - 使用文件hash作为根目录
   - 原始文件存放在 `{hash}/origin/` 目录
   - 解析文件存放在 `{hash}/parsed/` 目录
   - 图片存放在 `{hash}/images/` 目录

3. **异步处理**:
   - 文档上传后立即返回，处理在后台进行
   - 使用Celery任务队列
   - 支持进度追踪（通过SSE推送）

4. **级联删除**:
   - 删除文档时自动删除关联的chunks和images
   - 从MinIO删除所有相关文件

5. **错误处理**:
   - MinIO操作失败不影响数据库记录
   - 任务失败不影响其他任务执行

## 测试建议

### 单元测试

```python
# 测试文件上传
def test_upload_document():
    with open("test.pdf", "rb") as f:
        response = client.post("/documents/upload", files={"file": f})
        assert response.status_code == 200

# 测试文件去重
def test_duplicate_upload():
    # 上传相同文件两次，应返回相同doc_id
    pass

# 测试删除文档
def test_delete_document():
    # 删除文档后，应无法获取
    pass
```

### 集成测试

```python
# 测试完整流程
def test_full_document_processing():
    # 1. 上传文档
    # 2. 等待异步处理完成
    # 3. 验证分块已创建
    # 4. 验证向量已生成
    # 5. 验证已索引到Elasticsearch
    pass
```

## 相关文档

- [混合检索服务](./backend/src/services/README.md)
- [Agentic RAG工作流](./engine/workflow.md)
- [数据库设计](./design.md)
