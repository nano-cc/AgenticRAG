## Qwen Added Memories
- 项目使用 uv 作为包管理工具，通过 `uv pip` 命令管理依赖。Python 虚拟环境位于项目根目录的 `.venv` 目录中。执行 Python 脚本时应使用 `.venv/bin/python` 或激活虚拟环境后运行。
- ## BedtimeNews Agent 项目架构概述

### 项目定位
基于 **Agentic RAG**（检索增强生成）架构的知识库问答系统，支持多格式文档上传、多模态处理、混合检索（向量+关键词+RRF融合）、智能问答。

### 技术栈核心
- **前端**：Chainlit 聊天 UI
- **后端**：FastAPI
- **Agent 引擎**：LangGraph
- **异步任务**：Celery + Redis
- **向量数据库**：PostgreSQL + pgvector
- **关键词检索**：Elasticsearch
- **对象存储**：MinIO
- **消息代理**：Redis

### 主要模块职责

#### 1. engine/ - Agent 核心引擎
- **graph.py**: LangGraph 主工作流（route -> query_gen -> rag_retrieval -> relevance_check -> update_context -> sufficiency_check -> rag_response），支持最多5次迭代检索
- **rag.py**: RAG 检索模块（向量搜索+关键词搜索+RRF融合+图片RRF融合检索）
- **llm.py**: LLM 流式响应封装
- **embedding/**: Embedding 服务（调用 OpenAI API）
- **utils/**: 工具模块（PostgresClient、数据模型、配置）

#### 2. backend/ - FastAPI 后端服务
- 提供 RESTful API（会话管理、消息、文档、任务）
- 协调 Celery 异步任务
- SSE 流式推送（从 Redis Stream 读取 token 推送前端）
- 数据库 ORM 模型（Session、Message、Task、Document、DocChunk、DocImage）

#### 3. celery_worker/ - Celery 异步工作进程
- 执行耗时任务（聊天、文档处理）
- 通过 Redis Stream 推送流式事件
- 队列路由：chat_tasks -> chat 队列，ingest_tasks -> ingest 队列

#### 4. file_processor/ - 文件处理层
- 多格式文档解析（PDF、DOCX、TXT、Markdown、图片）
- PDF 处理：自动检测电子版/扫描版，使用 MinerU 解析，VLM 处理图片
- 图片处理：VLM 生成概述/详细描述/分类 -> Embedding -> 存入 PG + ES
- 文本分块：字符级、Markdown 级分割器


#### 6. tasks/ - Celery 任务定义
- chat_tasks.py: 聊天异步任务（流式+非流式）
- ingest_tasks.py: 文档摄入异步任务
- 被 backend 和 celery_worker 共享

#### 7. config/ - 全局配置
- Redis Stream 配置、消息格式定义
- 被 backend 和 celery_worker 共同使用

#### 8. frontend/ - Chainlit 聊天 UI
- 会话管理、流式聊天、文件上传

### Docker Compose 服务架构
- **postgres** (5432): 向量数据库（pgvector）
- **elasticsearch** (9200): 关键词检索
- **redis** (6379): Broker + Result Backend + Stream
- **minio** (9000): 对象存储
- **backend** (8000): FastAPI REST API
- **celery-worker**: 异步任务执行
- **celery-beat**: 定时任务调度
- **chainlit** (8501): 前端聊天 UI

### 核心数据流

**聊天流程**：
User -> Frontend -> Backend (POST /chat) -> 创建 Task -> Celery Worker (执行 LangGraph) -> Token 写入 Redis Stream -> Backend SSE 从 Stream 读取推送前端

**文档上传流程**：
User 上传 -> Frontend -> Backend (保存 MinIO + 创建 Document) -> Celery Worker (file_processor 处理：解析->分块->VLM图片->Embedding) -> 存入 PG + ES + MinIO


### 数据库核心表
- **doc_chunks**: 文档分块表（chunk_id, parent_id, content, embedding, chunk_level）
- **doc_images_context**: 图片上下文表（id, img_anchor_id, img_path, section_title, summary, detail_desc, context, summary_vec, detail_vec, img_type）
- **documents**: 文档元数据表
- **sessions**: 会话管理表
- **messages**: 消息记录表
- **tasks**: 异步任务状态表

注：目前engine中使用的是测试表而非主表，数据没有导入到主表中，所有都是查询的测试表，不需要修改这一部分

### 项目特点
1. 职责分离清晰的微服务架构
2. 混合检索：向量(pgvector) + 关键词(ES) + RRF 融合
3. 多模态支持：多格式文档+VLM图片理解
4. 真正的流式推送：Celery -> Redis Stream -> SSE -> Frontend
5. Agentic RAG：多轮迭代检索、相关性验证、Fallback 机制
6. 增量索引：基于 hash 检测变更避免重复处理
