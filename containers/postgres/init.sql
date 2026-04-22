-- PostgreSQL 初始化脚本
-- 启用 pgvector 扩展并创建系统所需表结构

-- 启用 pgvector 扩展
CREATE EXTENSION IF NOT EXISTS vector;

-- ==================== 会话管理表 ====================
CREATE TABLE IF NOT EXISTS sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title VARCHAR(500) NOT NULL DEFAULT '新会话',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 创建更新时间的触发器
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER update_sessions_updated_at
    BEFORE UPDATE ON sessions
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- ==================== 任务状态表 ====================
CREATE TYPE task_status_enum AS ENUM ('PENDING', 'RUNNING', 'SUCCESS', 'FAILURE', 'REVOKED');

CREATE TABLE IF NOT EXISTS tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_type VARCHAR(50) NOT NULL,
    status task_status_enum NOT NULL DEFAULT 'PENDING',
    progress_stage VARCHAR(255) DEFAULT NULL,
    error_msg TEXT DEFAULT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TRIGGER update_tasks_updated_at
    BEFORE UPDATE ON tasks
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- 创建索引加速查询
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_created_at ON tasks(created_at);

-- ==================== 消息记录表 ====================
CREATE TABLE IF NOT EXISTS messages (
    id BIGSERIAL PRIMARY KEY,
    session_id UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content TEXT NOT NULL,
    task_id UUID REFERENCES tasks(id) ON DELETE SET NULL,
    msg_type VARCHAR(20) NOT NULL DEFAULT 'text' CHECK (msg_type IN ('text', 'image', 'file')),
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 创建索引
CREATE INDEX IF NOT EXISTS idx_messages_session_id ON messages(session_id);
CREATE INDEX IF NOT EXISTS idx_messages_task_id ON messages(task_id);
CREATE INDEX IF NOT EXISTS idx_messages_created_at ON messages(created_at);
CREATE INDEX IF NOT EXISTS idx_messages_is_deleted ON messages(is_deleted);

-- ==================== 文档管理表 ====================
CREATE TABLE IF NOT EXISTS documents (
    doc_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    file_name TEXT NOT NULL,
    file_hash TEXT NOT NULL UNIQUE,
    file_path TEXT NOT NULL,
    parsed_path TEXT,
    postfix TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 创建索引
CREATE INDEX IF NOT EXISTS idx_documents_file_hash ON documents(file_hash);
CREATE INDEX IF NOT EXISTS idx_documents_created_at ON documents(created_at);

-- ==================== 文档分块表 (父子块结构) ====================
CREATE TABLE IF NOT EXISTS doc_chunks (
    chunk_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    doc_id UUID NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    parent_id UUID REFERENCES doc_chunks(chunk_id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    embedding vector(1536),
    chunk_level INTEGER NOT NULL DEFAULT 1 CHECK (chunk_level IN (0, 1))
);

-- 创建索引
CREATE INDEX IF NOT EXISTS idx_doc_chunks_doc_id ON doc_chunks(doc_id);
CREATE INDEX IF NOT EXISTS idx_doc_chunks_parent_id ON doc_chunks(parent_id);
CREATE INDEX IF NOT EXISTS idx_doc_chunks_embedding ON doc_chunks USING ivfflat (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_doc_chunks_chunk_level ON doc_chunks(chunk_level);

-- ==================== 图片表 (多模态 RAG) ====================
CREATE TABLE IF NOT EXISTS doc_images (
    img_anchor_id TEXT PRIMARY KEY,
    doc_id UUID NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    img_path TEXT NOT NULL,
    summary TEXT,
    detail_desc TEXT,
    context_text TEXT,
    summary_vec vector(1536),
    detail_vec vector(1536),
    img_type TEXT,
    postfix TEXT NOT NULL
);

-- 创建索引
CREATE INDEX IF NOT EXISTS idx_doc_images_doc_id ON doc_images(doc_id);
CREATE INDEX IF NOT EXISTS idx_doc_images_summary_vec ON doc_images USING ivfflat (summary_vec vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_doc_images_detail_vec ON doc_images USING ivfflat (detail_vec vector_cosine_ops);
CREATE INDEX IF NOT EXISTS idx_doc_images_img_type ON doc_images(img_type);

-- ==================== 添加列注释 (PostgreSQL 语法) ====================
COMMENT ON COLUMN tasks.task_type IS '任务类型：chat, ingest';
COMMENT ON COLUMN tasks.progress_stage IS '当前执行阶段描述';
COMMENT ON COLUMN tasks.error_msg IS '错误信息';
COMMENT ON COLUMN documents.file_path IS 'MinIO 中的对象存储地址';
COMMENT ON COLUMN documents.parsed_path IS 'MinerU 转换后的原始 Markdown 文本路径';
COMMENT ON COLUMN doc_chunks.chunk_level IS '0: 父块 (标题层级), 1: 子块 (检索单元)';
COMMENT ON COLUMN doc_images.img_path IS '图片在 MinIO 中的存储路径';
COMMENT ON COLUMN doc_images.summary IS 'VLM: 一句话概述';
COMMENT ON COLUMN doc_images.detail_desc IS 'VLM: 详细描述';
COMMENT ON COLUMN doc_images.context_text IS '截取的原始 MD 层级上下文';
COMMENT ON COLUMN doc_images.img_type IS '自动识别：chart, photo, table...';

-- ==================== 添加表注释 ====================
COMMENT ON TABLE sessions IS '会话管理表';
COMMENT ON TABLE tasks IS '任务状态表';
COMMENT ON TABLE messages IS '消息记录表';
COMMENT ON TABLE documents IS '文档管理表';
COMMENT ON TABLE doc_chunks IS '文档分块表 (父子块结构)';
COMMENT ON TABLE doc_images IS '图片表 (多模态 RAG)';

COMMENT ON DATABASE pesticide_db IS 'Agent 系统数据库 - 支持 RAG 和多模态检索';
