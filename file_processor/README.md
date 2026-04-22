# File Processor 模块

文件处理模块 - 支持多种文件格式的解析、处理、切片和存储

## 功能特性

- **多格式支持**: TXT、Markdown、DOCX、图片、PDF（电子版/扫描版）
- **智能切片**: 
  - TXT/DOCX: 按字符数切分
  - Markdown: 按标题层级切分 + 字符数二次切分
  - 图片: VLM生成概述和详细描述
  - PDF: MinerU处理成Markdown + 图片提取
- **向量生成**: 自动生成文本和图片描述的embedding向量
- **多存储支持**: PostgreSQL (pgvector)、MinIO、Elasticsearch
- **父子索引**: 支持父文档(标题)和子文档(检索单元)的层级结构

## 目录结构

```
file_processor/
├── config.py                    # 配置项（含向量维度）
├── router.py                    # 路由模块（只负责分发）
├──
├── pipelines/                   # 独立处理链
│   ├── base.py                  # 链路基类
│   ├── txt_pipeline.py          # txt处理链
│   ├── markdown_pipeline.py     # markdown处理链
│   ├── docx_pipeline.py         #   docx处理链（纯文本）
│   ├── image_pipeline.py        # 图片处理链
│   └── pdf_pipeline.py          # pdf处理链
│
├── components/                  # 共享组件
│   ├── embedding/               # Embedding组件
│   ├── splitters/               # 切片器
│   ├── vlm/                     # VLM处理
│   ├── mineru/                  # MinerU调用（Mock）
│   └── storage/                 # 存储层
│       ├── minio_storage.py
│       ├── pg_storage.py
│       └── es_storage.py
│
└── utils/                       # 工具类
    ├── image_extractor.py
    └── file_utils.py
```

## 配置说明

主要配置项（在 `config.py` 中）：

```python
# 切片配置
TXT_CHUNK_SIZE = 1000          # txt字符切片大小
TXT_CHUNK_OVERLAP = 100        # 切片重叠
MD_HEADER_LEVELS = [1, 2, 3]   # markdown标题层级
MD_MAX_CHUNK_SIZE = 2000       # markdown最大切片
DOCX_CHUNK_SIZE = 1500         # docx字符切片大小

# Embedding配置
EMBEDDING_MODEL = "doubao-embedding-vision-251215"
EMBEDDING_DIMENSION = 2048      # 向量维度（可配置）
EMBEDDING_BATCH_SIZE = 20        # 批量大小

# MinerU配置
MINERU_API_URL = "http://mineru:8000"
MINERU_MOCK_DIR = "/path/to/mineru/output"  # Mock模式使用

# 存储配置
MINIO = "documents"
ES_CHUNK_INDEX = "doc_chunks"
ES_IMAGE_INDEX = "doc_images"
```

## 使用方法

### 基本使用

```python
import asyncio
import uuid
from file_processor import FileRouter

async def process_file():
    router = FileRouter()
    
    doc_id = uuid.UUID("your-document-id")  # 已存在的Document记录ID
    document_metadata = {
        'file_name': 'example.pdf',
        'file_hash': 'abc123...',
        'file_path': 'abc123.../origin/origin.pdf',
        'postfix': 'pdf'
    }
    
    result = await router.route(
        file_path='/local/path/to/example.pdf',
        file_postfix='pdf',
        doc_id=doc_id,
        document_metadata=document_metadata
    )
    
    print(f"处理结果: {result}")
    # {
    #     'success': bool,
    #     'chunks_count': int,
    #     'images_count': int,
    #     'errors': list
    # }

asyncio.run(process_file())
```

### 支持的文件类型

| 后缀 | 处路链 | 特性 |
|------|--------|------|
| .txt | TxtPipeline | 字符切分 + embedding |
| .md, .markdown | MarkdownPipeline | 标题切分 + 图片提取 + VLM |
| .docx | DocxPipeline | 字符切分 + embedding（纯文本） |
| .jpg, .jpeg, .png, .gif, .bmp | ImagePipeline | VLM处理 + embedding |
| .pdf | PdfPipeline | MinerU处理 + 标题切分 + 图片提取 |

## MinIO路径规则

```
原始文件（后端已上传，不处理）：
{file_hash}/origin/origin{postfix}

扫描版PDF处理结果：
{file_hash}/markdown/full.md
{file_hash}/images/{filename}
```

## 处理流程

### TXT/DOCX流程
1. 读取文件内容
2. 字符切分（固定大小 + 重叠）
3. 生成所有子文本块的embedding向量
4. 保存chunks到PostgreSQL
5. 索引chunks到Elasticsearch

### Markdown流程
1. 读取markdown内容
2. 提取图片和上下文
3. VLM处理图片（生成描述）
4. 生成图片描述的embedding向量
5. 保存images到PostgreSQL
6. 标题层级切分 → 父文档
7. 父文档按字符数切分 → 子文档
8. 生成子文档的embedding向量
9. 保存chunks到PostgreSQL
10. 索引到Elasticsearch

### 图片流程
1. 读取图片文件
2. VLM处理（生成描述）
3. 生成描述的embedding向量
4. 上传MinIO
5. 保存到PostgreSQL
6. 索引到Elasticsearch

### PDF流程（扫描版）
1. MinerU处理（Mock模式：复制预设目录）
2. 下载markdown和图片
3. 提取图片和上下文
4. VLM处理图片
5. 生成embedding向量
6. 上传markdown和图片到MinIO
7. 保存images到PostgreSQL
8. 标题层级切分 + 字符切分
9. 生成子文档embedding向量
10. 保存chunks到PostgreSQL
11. 索引到Elasticsearch
12. 清理临时文件

## 数据结构

### DocChunk（父子索引）

```python
{
    'chunk_id': UUID,
    'doc_id': UUID,
    'parent_id': UUID|None,      # 父文档的chunk_id
    'content': str,
    'embedding': List[float]|None, # 仅子块需要
    'chunk_level': int            # 0=父, 1=子
}
```

### DocImage

```python
{
    'img_anchor_id': str,         # 文件名
    'doc_id': UUID,
    'img_path': str,              # MinIO路径
    'summary': str,               # VLM生成
    'detail_desc': str,           # VLM生成
    'context_text': str,          # 图片上下文
    'img_type': str,              # 图片类型
    'summary_vec': List[float],   # embedding生成
    'detail_vec': List[float]     # embedding生成
}
```

## 依赖项

```
sqlalchemy
pgvector
minio
elasticsearch
pymupdf
python-docx (可选，处理docx)
```

## 注意事项

1. **Document记录**: 模块不处理Document记录的创建，需要外部传入doc_id
2. **原始文件**: 后端已上传，本模块不处理原始文件上传
3. **临时文件**: 处理完成后自动清理
4. **向理维度**: EMBEDDING_DIMENSION配置在config.py中，可调整
5. **MinerU Mock**: 当前使用Mock模式，从预设目录复制结果

## 测试

```bash
PYTHONPATH=/path/to/bedtimenews-agent python3 file_processor/test_processor.py
```
