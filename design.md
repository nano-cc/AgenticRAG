1.  技术栈：前端使用chainlit不变，界面需要改动，增加会话管理界面，可以上传文档作为知识库，后端使用redis+celery+sse实时异步流式推送消息 2.  
 功能模块：后端功能模块包括：a. 会话管理：新增会话，删除会话，修改会话标题 b.  
 消息管理模块，新增消息，删除消息，查询消息记录等等，agent循环放到celery模块中异步执行，使用redis作为broker和backend，使用sse实时推送消    
 息 c.  
 文档处理层，负责接受文档（pdf或者docx或者图片等等多种格式的文档），不同文档使用不同的解析流程，可以自定义解析流程，这一部分的设计需要消  
 可扩展性，已于变更优化已有处理流程 d.后端使用postgresql作为关系型数据库以及向量数据库，使用elastic search进行关键词检索或者混合检索  
 e. 计划实现多模态rag，图片经过vlm解释成文本之后存储在专门的向量表中 f. 日志记录与审计，系统运行每个流程都需要记录本地日志  
 请从一名专业的软件工程师与架构师的角度，对系统的架构进行设计，不需要实现，给出系统的功能模块设计，目录结构，实体类设计，流程图设计，er图设计

总体架构：
会话管理：会话信息增删查

| 字段         | 类型          | 说明   |
| ---------- | ----------- | ---- |
| id         | UUID        | 主键   |
| title      | String(500) | 会话标题 |
| created_at | DateTime    | 创建时间 |
| updated_at | DateTime    | 更新时间 |

消息管理：新增、删除消息
新增消息：后端接收到请求，生成task_id，task表中记录任务状态，向redis中发布任务，celery接收task_id对应异步任务并处理，过程中事件推送到redis,服务器端监听redis task对应频道，并通过sse推送给前端，任务结束更新task表和消息记录表
删除消息：直接从postgresql中删除对应消息记录

task表追踪异步状态（先只用这个id，前端通过这个id连接sse）

| **字段名**          | **类型**        | **描述**                                                     | **备注**                 |
| ---------------- | ------------- | ---------------------------------------------------------- | ---------------------- |
| `id`             | UUID / String | 主键，对应 Celery 的 `task_id`                                   | 前端建立 SSE 连接的唯一凭证       |
| `task_type`      | String        | 任务类型 (`chat`, `ingest`)                                    | 区分是对话任务还是文件处理任务        |
| `status`         | Enum          | 状态 (`PENDING`, `RUNNING`, `SUCCESS`, `FAILURE`, `REVOKED`) | 映射 Celery 内部状态         |
| `progress_stage` | String        | 当前执行阶段描述                                                   | 如：“正在检索向量库”、“模型思考中...” |
| `error_msg`      | Text          | 错误信息                                                       | 任务失败时记录异常堆栈或原因         |
| `created_at`     | DateTime      | 创建时间                                                       | 默认 `now()`             |
| `updated_at`     | DateTime      | 最后更新时间                                                     | 每次状态变更时更新              |
message表记录会话消息记录

| **字段名**      | **类型**        | **描述**                             | **备注**                        |
| ------------ | ------------- | ---------------------------------- | ----------------------------- |
| `id`         | BigInt / UUID | 主键                                 |                               |
| `session_id` | UUID          | 所属会话 ID                            | 外键，关联 `Session` 表             |
| `role`       | String        | 角色 (`user`, `assistant`, `system`) |                               |
| `content`    | Text          | 最终文本内容                             | 任务完成后更新此字段                    |
| `task_id`    | UUID          | 关联的任务 ID                           | 外键，关联 `Task.id`，可为空 (用户消息无任务) |
| `msg_type`   | String        | 消息类型 (`text`, `image`, `file`)     | 用于前端渲染逻辑                      |
| `is_deleted` | Boolean       | 逻辑删除标记                             | 默认 `false`                    |
| `created_at` | DateTime      | 创建时间                               |                               |

文档处理部分：
documents 文档表：

| **字段名**         | **类型**    | **约束**        | **描述**                    |
| --------------- | --------- | ------------- | ------------------------- |
| **doc_id**      | UUID      | PRIMARY KEY   | 文档唯一标识符                   |
| **file_name**   | TEXT      | NOT NULL      | 原始文件名（如：农药分析手册.pdf）       |
| file_hash       | TEXT      | NOT NULL      | 文件hash值，避免重复上传            |
| **file_path**   | TEXT      | NOT NULL      | **物理路径：MinIO 中的对象存储地址**   |
| **parsed_path** | TEXT      | -             | MinerU 转换后的原始 Markdown 文本 |
| **created_at**  | TIMESTAMP | DEFAULT NOW() | 上传时间                      |
| postfix         | TEXT      | NOT NULL      | 文件后缀名                     |

minio中hash作为前缀，放所有文件相关内容，原始文件统一放在raw/origin.{后缀}的位置

doc_chunks 文档父子分块表：

| **字段名**         | **类型**       | **约束**                   | **描述**                     |
| --------------- | ------------ | ------------------------ | -------------------------- |
| **chunk_id**    | UUID         | PRIMARY KEY              | 切片唯一标识符                    |
| **doc_id**      | UUID         | **REFERENCES documents** | **所属文档 ID**                |
| **parent_id**   | UUID         | REFERENCES doc_chunks    | 指向父块 ID（若为父块则为 NULL）       |
| **content**     | TEXT         | NOT NULL                 | 文本内容（包含 ``）                |
| **embedding**   | VECTOR(1536) | INDEX (IVFFlat/HNSW)     | **仅子块需要生成并存入此向量**          |
| **chunk_level** | INT          | DEFAULT 1                | 0: 父块 (标题层级), 1: 子块 (检索单元) |

doc_images 图片表：

| **字段名**           | **类型**       | **约束**                   | **描述**                      |
| ----------------- | ------------ | ------------------------ | --------------------------- |
| **img_anchor_id** | TEXT         | PRIMARY KEY              | 锚点 ID（如：IMG_a1b2）           |
| **doc_id**        | UUID         | **REFERENCES documents** | **所属文档 ID**                 |
| **img_path**      | TEXT         | NOT NULL                 | 图片在 MinIO 中的存储路径            |
| **summary**       | TEXT         | -                        | VLM：一句话概述                   |
| **detail_desc**   | TEXT         | -                        | VLM：详细描述（图表/画面风格）           |
| **context_text**  | TEXT         | -                        | 截取的原始 MD 层级上下文              |
| **summary_vec**   | VECTOR(1536) | INDEX                    | 概述向量（用于“以文搜图”）              |
| **detail_vec**    | VECTOR(1536) | INDEX                    | 细节向量（用于“以细节搜图”）             |
| **img_type**      | TEXT         | -                        | 自动识别：chart, photo, table... |
| postfix           | TEXT         | NOT NULL                 | 图片文件后缀名                     |

文件锚点id结合postfix作为后缀名，放在文档hash目录下images/id.{postfix}的位置

流程说明：上传文件后，先保存到minio,然后数据库更新文档记录表，然后调用mineru api对文档进行处理（mvp版本先不处理分片逻辑，后续可以增加大文件分块合并处理逻辑），处理之后得到markdown文件以及对应图片，需要先处理图片，遍历所有图片，截取上下文（过长需要截断），然后交给vlm输出图片概述以及详细讲解和图片分类（按照表中字段来），然后计算锚点id,结合后缀保存到minio中对应位置，需要embedding的embedding之后插入数据库表，需要把markdown中插入图片的描述符改成在minio中锚点的描述，可以把图片路径改成在minio中保存的路径。然后对markdown进行分片并保存到分块表中