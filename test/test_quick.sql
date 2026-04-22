-- ============================================================
-- 快速测试 SQL - 在现有数据库上运行
-- ============================================================

-- 连接到数据库：
-- docker exec -it pesticideRAG-postgres psql -U postgres_user -d pesticide_db

-- 或者：
-- docker exec pesticideRAG-postgres psql -U postgres_user -d pesticide_db -c "SQL 语句"

-- ==================== 1. 基础查询 ====================

-- 查看记录数
SELECT COUNT(*) FROM doc_chunks_zh;

-- 查看前 3 条记录的 tsvector
SELECT chunk_id, content_tsv FROM doc_chunks_zh LIMIT 3;

-- ==================== 2. simple 分词演示 ====================

-- simple 分词效果
SELECT to_tsvector('simple', '农药制剂加工方法') AS simple_vector;

-- 查看分词后的结果（带位置）
SELECT to_tsvector('simple', '农药 制剂 加工 方法') AS simple_vector;

-- ==================== 3. 全文检索测试 ====================

-- 搜索「农药」
SELECT COUNT(*) as count FROM doc_chunks_zh 
WHERE content_tsv @@ plainto_tsquery('simple', '农药');

-- 搜索「制剂」
SELECT COUNT(*) as count FROM doc_chunks_zh 
WHERE content_tsv @@ plainto_tsquery('simple', '制剂');

-- 搜索「水分散粒剂」
SELECT COUNT(*) as count FROM doc_chunks_zh 
WHERE content_tsv @@ plainto_tsquery('simple', '水分散粒剂');

-- 带相关性排序的前 5 条结果
SELECT 
    chunk_id,
    ts_rank_cd(content_tsv, plainto_tsquery('simple', '农药制剂')) AS relevance,
    LEFT(content, 100) AS preview
FROM doc_chunks_zh
WHERE content_tsv @@ plainto_tsquery('simple', '农药制剂')
ORDER BY relevance DESC
LIMIT 5;

-- ==================== 4. LIKE 查询对比 ====================

-- LIKE 查询「农药」
SELECT COUNT(*) as count FROM doc_chunks_zh 
WHERE content ILIKE '%农药%';

-- LIKE 查询「制剂」
SELECT COUNT(*) as count FROM doc_chunks_zh 
WHERE content ILIKE '%制剂%';

-- LIKE 查询前 5 条
SELECT chunk_id, LEFT(content, 100) AS preview
FROM doc_chunks_zh
WHERE content ILIKE '%农药制剂%'
LIMIT 5;

-- ==================== 5. 性能对比 ====================

-- tsvector + GIN 索引（应该很快）
EXPLAIN ANALYZE
SELECT chunk_id FROM doc_chunks_zh
WHERE content_tsv @@ plainto_tsquery('simple', '农药');

-- LIKE 查询（全表扫描，较慢）
EXPLAIN ANALYZE
SELECT chunk_id FROM doc_chunks_zh
WHERE content ILIKE '%农药%';

-- ==================== 6. 查看索引使用情况 ====================

-- 查看索引
SELECT indexname, indexdef 
FROM pg_indexes 
WHERE tablename = 'doc_chunks_zh';

-- 查看表大小
SELECT 
    pg_size_pretty(pg_total_relation_size('doc_chunks_zh')) AS total_size,
    pg_size_pretty(pg_relation_size('doc_chunks_zh')) AS table_size,
    pg_size_pretty(pg_total_relation_size('idx_content_tsv')) AS index_size;
