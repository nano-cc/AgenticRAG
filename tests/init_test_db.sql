-- 创建测试数据库
CREATE DATABASE pesticide_test_db;

-- 连接到测试数据库
\c pesticide_test_db;

-- 启用 pgvector 扩展
CREATE EXTENSION IF NOT EXISTS vector;

-- 方式一：仅图片
CREATE TABLE doc_images_direct (
    id SERIAL PRIMARY KEY,
    img_anchor_id TEXT UNIQUE NOT NULL,
    line_number INT NOT NULL,
    img_path TEXT NOT NULL,
    section_title TEXT,
    summary TEXT,
    detail_desc TEXT,
    context TEXT DEFAULT NULL,
    summary_vec VECTOR (2048),
    detail_vec VECTOR (2048),
    img_type TEXT,
    postfix TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

-- 创建索引
CREATE INDEX idx_direct_summary_vec ON doc_images_direct USING ivfflat (summary_vec vector_cosine_ops);

CREATE INDEX idx_direct_detail_vec ON doc_images_direct USING ivfflat (detail_vec vector_cosine_ops);

CREATE INDEX idx_direct_img_anchor ON doc_images_direct (img_anchor_id);

-- 方式二：图片+上下文
CREATE TABLE doc_images_context (
    id SERIAL PRIMARY KEY,
    img_anchor_id TEXT UNIQUE NOT NULL,
    line_number INT NOT NULL,
    img_path TEXT NOT NULL,
    section_title TEXT,
    summary TEXT,
    detail_desc TEXT,
    context TEXT,
    summary_vec VECTOR (2048),
    detail_vec VECTOR (2048),
    img_type TEXT,
    postfix TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

-- 创建索引
CREATE INDEX idx_context_summary_vec ON doc_images_context USING ivfflat (summary_vec vector_cosine_ops);

CREATE INDEX idx_context_detail_vec ON doc_images_context USING ivfflat (detail_vec vector_cosine_ops);

CREATE INDEX idx_context_img_anchor ON doc_images_context (img_anchor_id);

-- 查询测试
\dt \d doc_images_direct \d doc_images_context