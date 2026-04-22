# 文档上传处理架构图

## 系统架构

```mermaid
graph TB
    subgraph "前端层"
        Chainlit[Chainlit<br/>用户界面]
    end
    
    subgraph "后端层"
        FastAPI[FastAPI<br/>API网关]
        PostgreSQL[(PostgreSQL<br/>+ pgvector)]
        Elasticsearch[(Elasticsearch<br/>关键词检索)]
    end
    
    subgraph "存储层"
        MinIO[(MinIO<br/>对象存储)]
    end
    
    subgraph "异步处理层"
        Redis[Redis<br/>消息队列]
        Celery[Celery Worker<br/>异步处理]
    end
    
    subgraph "外部服务"
        MinerU[MinerU<br/>文档解析]
        VLM[VLM<br/>视觉语言模型]
        OpenAI[OpenAI<br/>嵌入向量]
    end
    
    Chainlit -->|上传文件| FastAPI
    FastAPI -->|读写| PostgreSQL
    FastAPI -->|存储/下载| MinIO
    FastAPI -->|提交任务| Redis
    
    Redis -->|消费任务| Celery
    Celery -->|下载/上传| MinIO
    Celery -->|读写| PostgreSQL
    Celery -->|索引| Elasticsearch
    Celery -->|调用| MinerU
    Celery -->|调用| VLM
    Celery -->|调用| OpenAI
    
    style Chainlit fill:#3498db
    style FastAPI fill:#e74c3c
    style PostgreSQL fill:#f39c12
    style Elasticsearch fill:#9b59b6
    style MinIO fill:#1abc9c
    style Redis fill:#e67e22
    style Celery fill:#34495e
    style MinerU fill:#16a085
    style VLM fill:#2ecc71
    style OpenAI fill:#8e44ad
```

## 文档上传流程

```mermaid
sequenceDiagram
    participant U as 用户
    participant F as Chainlit前端
    participant B as FastAPI后端
    participant M as MinIO
    participant DB as PostgreSQL
    participant R as Redis
    participant C as Celery Worker
    
    U->>F: 选择文件上传
    F->>B: POST /documents/upload
    B->>B: 1. 验证文件类型
    B->>B: 2. 计算文件hash (SHA256)
    B->>DB: 3. 查询 documents 表
    
    alt 文件已存在
        DB-->>B: 返回已有文档
        B-->>F: 返回文档信息
        F-->>U: 显示文档已存在
    else 新文件
        B->>M: 4. 上传文件<br/>{hash}/origin/origin.{postfix}
        M-->>B: 返回文件路径
        
        B->>DB: 5. 插入 documents 表
        DB-->>B: 返回 doc_id
        
        B->>R: 6. 提交异步任务
        R-->>B: 返回 task_id
        
        B-->>F: 返回文档信息
        F-->>U: 显示上传成功
        
        Note over C: 异步处理开始
        C->>R: 获取任务
        C->>M: 下载原始文件
        C->>C: 调用MinerU解析
        C->>C: 提取并处理图片
        C->>M: 保存解析结果
        C->>C: 文档分块
        C->>C: 生成嵌入向量
        C->>DB: 保存 chunks/images
        C->>C: 索引到Elasticsearch
        C->>R: 更新任务状态
    end
```

## MinIO 存储结构

```mermaid
graph TD
    Root[documents bucket] --> Hash1[a1b2c3d4e5f6...<br/>文档1 hash]
    Root --> Hash2[b2c3d4e5f6g7...<br/>文档2 hash]
    
    Hash1 --> Origin1[origin]
    Hash1 --> Parsed1[parsed]
    Hash1 --> Images1[images]
    
    Origin1 --> File1[origin.pdf<br/>原始文件]
    Parsed1 --> Markdown1[parsed.md<br/>解析结果]
    Images1 --> Img1[IMG_001.jpg<br/>图片1]
    Images1 --> Img2[IMG_002.jpg<br/>图片2]
    
    style Root fill:#3498db
    style Hash1 fill:#e74c3c
    style Hash2 fill:#e74c3c
    styleFile1 fill:#f39c12
    style Markdown1 fill:#1abc9c
    style Img1 fill:#9b59b6
    style Img2 fill:#9b59b6
```

## 异步任务处理流程

```mermaid
graph TB
    Start([任务开始]) --> Download[从MinIO下载原始文件]
    Download --> Parser[调用MinerU解析文档]
    Parser --> Extract[提取图片]
    
    Extract --> HasImages{有图片?}
    HasImages -->|是| ProcessImg[处理图片]
    HasImages -->|否| SaveMD
    
    ProcessedImg --> ProcessImg[VLM生成描述<br/>保存到MinIO]
    ProcessImg --> SaveMinSaveMD[保存Markdown<br/>到MinIO]
    
    SaveMD --> Chunk[文档分块]
    Chunk --> ParentChild[生成父子结构]
    
    ParentChild --> Chunks{有子块?}
    Chunks -->|是| GenerateVec[生成嵌入向量]
    Chunks -->|否| SaveDB
    
    GenerateVec --> SaveDB[保存到PostgreSQL]
    SaveDB --> IndexES[索引到Elasticsearch]
    IndexES --> UpdateStatus[更新任务状态]
    UpdateStatus --> End([任务完成])
    
    style Download fill:#3498db
    style Parser fill:#e74c3c
    style Extract fill:#f39c12
    style ProcessImg fill:#9b59b6
    style SaveMD fill:#1abc9c
    style Chunk fill:#e67e22
    style GenerateVec fill:#2ecc71
    style SaveDB fill:#8e44ad
    style IndexES fill:#16a085
```

## 数据库关联关系

```mermaid
erDiagram
    documents ||--o{ doc_chunks : "拥有"
    documents ||--o{ doc_images : "包含"
    doc_chunks }o--|| doc_chunks : "父子"
    
    documents {
        uuid doc_id PK
        text file_name
        text file_hash UK
        text file_path
        text parsed_path
        text postfix
        timestamp created_at
    }
    
    doc_chunks {
        uuid chunk_id PK
        uuid doc_id FK
        uuid parent_id FK
        text content
        vector embedding
        int chunk_level
    }
    
    doc_images {
        text img_anchor_id PK
        uuid doc_id FK
        text img_path
        text summary
        text detail_desc
        text context_text
        vector summary_vec
        vector detail_vec
        text img_type
        text postfix
    }
```

## 检索流程

```mermaid
graph TB
    UserQuery([用户查询]) --> Embed[生成查询向量]
    Embed --> Parallel{并行检索}
    
    Parallel -->|向量检索| Vector[PostgreSQL向量检索]
    Parallel -->|关键词检索| Keyword[Elasticsearch关键词检索]
    
    Vector --> Chunks[检索文档分块]
    Vector --> Images[检索图片]
    
    Keyword --> KChunks[检索分块关键词]
    Keyword --> KImages[检索图片关键词]
    
    Chunks --> Merge1[合并向量结果]
    Images --> Merge1
    KChunks --> Merge2[合并关键词结果]
    KImages --> Merge2
    
    Merge1 --> FinalMerge[混合检索结果]
    Merge2 --> FinalMerge
    
    FinalMerge --> Dedup[去重]
    Dedup --> Sort[按分数排序]
    Sort --> TopK[返回Top-K]
    
    style Embed fill:#3498db
    style Vector fill:#e74c3c
    style Keyword fill:#f39c12
    style Merge1 fill:#9b59b6
    style Merge2 fill:#9b59b6
    style FinalMerge fill:#1abc9c
    style Dedup fill:#e67e22
    style Sort fill:#2ecc71
    style TopK fill:#8e44ad
```

## 部署架构

```mermaid
graph TB
    subgraph "Docker Compose"
        subgraph "Frontend"
            Chainlit[chainlit:8000]
        end
        
        subgraph "Backend"
            FastAPI[fastapi:8000]
        end
        
        subgraph "Worker"
            Celery[celery_worker]
        end
        
        subgraph "Database"
            PostgreSQL[postgres:5432]
        end
        
        subgraph "Search"
            Elasticsearch[elasticsearch:9200]
        end
        
        subgraph "Storage"
            MinIO[minio:9000]
        end
        
        subgraph "Cache"
            Redis[redis:6379]
        end
    end
    
    Chainlit -.->|HTTP| FastAPI
    FastAPI -->|SQL| PostgreSQL
    FastAPI -->|HTTP| Elasticsearch
    FastAPI -->|S3| MinIO
    FastAPI -->|Redis| Redis
    Celery -->|SQL| PostgreSQL
    Celery -->|HTTP| Elasticsearch
    Celery -->|S3| MinIO
    Celery -->|Redis| Redis
    
    style Chainlit fill:#3498db
    style FastAPI fill:#e74c3c
    style Celery fill:#f39c12
    style PostgreSQL fill:#9b59b6
    style Elasticsearch fill:#1abc9c
    style MinIO fill:#e67e22
    style Redis fill:#2ecc71
```
