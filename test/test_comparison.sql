-- ============================================================
-- PostgreSQL 中文分词方案对比测试
-- simple vs jieba
-- ============================================================

-- ==================== 1. simple 配置（当前可用） ====================

-- 查看 simple 的分词效果
SELECT to_tsvector('simple', '农药制剂加工方法') AS simple_vector;
-- 结果：'农药制剂加工方法':1  ← 整个当作一个词

SELECT to_tsvector('simple', '水分散粒剂 乳油 悬浮剂') AS simple_vector;
-- 结果：'乳油':2 '悬浮剂':3 '水分散粒剂':1  ← 按空格分隔

-- 检索测试
SELECT COUNT(*) FROM doc_chunks_zh 
WHERE content_tsv @@ plainto_tsquery('simple', '农药');

SELECT COUNT(*) FROM doc_chunks_zh 
WHERE content_tsv @@ plainto_tsquery('simple', '制剂');


-- ==================== 2. jieba 配置（需要安装 pg_jieba） ====================

-- 安装扩展（首次运行）
-- CREATE EXTENSION IF NOT EXISTS pg_jieba;

-- 查看 jieba 的分词效果
SELECT to_tsvector('jieba', '农药制剂加工方法') AS jieba_vector;
-- 预期结果：'农药':1 '制剂':2 '加工':3 '方法':4  ← 正确分词

SELECT to_tsvector('jieba', '水分散粒剂乳油悬浮剂') AS jieba_vector;
-- 预期结果：'乳油':2 '悬浮剂':3 '水分散粒剂':1  ← 自动识别词边界

-- 检索测试（需要 jieba 表）
-- SELECT COUNT(*) FROM doc_chunks_jieba 
-- WHERE content_tsv @@ plainto_tsquery('jieba', '农药');


-- ==================== 3. 分词对比 ====================

-- 测试文本
-- "中国农药研究与应用全书"

-- simple 分词
SELECT to_tsvector('simple', '中国农药研究与应用全书');
-- 结果：'中国农药研究与应用全书':1

-- jieba 分词（预期）
-- '中国':1 '农药':2 '研究':3 '应用':5 '全书':6

-- 测试文本
-- "农药制剂在水中分散成悬浮液"

-- simple 分词
SELECT to_tsvector('simple', '农药制剂在水中分散成悬浮液');
-- 结果：'农药制剂在水中分散成悬浮液':1

-- jieba 分词（预期）
-- '农药':1 '制剂':2 '水中':3 '分散':4 '悬浮液':6


-- ==================== 4. LIKE 查询对比 ====================

-- LIKE 查询（不依赖分词）
SELECT COUNT(*) FROM doc_chunks_zh 
WHERE content ILIKE '%农药%';

SELECT COUNT(*) FROM doc_chunks_zh 
WHERE content ILIKE '%制剂%';

SELECT COUNT(*) FROM doc_chunks_zh 
WHERE content ILIKE '%农药制剂%';


-- ==================== 5. 检索效果对比 ====================

-- simple + tsvector
SELECT COUNT(*) FROM doc_chunks_zh 
WHERE content_tsv @@ plainto_tsquery('simple', '农药');

-- LIKE
SELECT COUNT(*) FROM doc_chunks_zh 
WHERE content ILIKE '%农药%';

-- 差异原因：
-- simple 需要「农药」是独立词（前后有空格/标点）
-- LIKE 只要包含「农药」这两个字就匹配


-- ==================== 6. 查看实际数据示例 ====================

-- 查看包含「农药」的记录
SELECT chunk_id, LEFT(content, 150) AS preview
FROM doc_chunks_zh
WHERE content ILIKE '%农药%'
LIMIT 3;

-- 查看 tsvector 的实际内容
SELECT chunk_id, content_tsv
FROM doc_chunks_zh
LIMIT 3;


-- ==================== 7. 性能测试 ====================

-- 查看查询计划（simple + GIN）
EXPLAIN ANALYZE
SELECT chunk_id FROM doc_chunks_zh
WHERE content_tsv @@ plainto_tsquery('simple', '农药');

-- 查看查询计划（LIKE）
EXPLAIN ANALYZE
SELECT chunk_id FROM doc_chunks_zh
WHERE content ILIKE '%农药%';


-- ==================== 8. 结论 ====================

-- simple 配置：
-- ✅ 优点：无需安装扩展，开箱即用
-- ❌ 缺点：中文被当作整体，检索精度低
-- 适用场景：数据量小，检索要求不高

-- jieba 配置：
-- ✅ 优点：中文分词准确，检索精度高
-- ✅ 优点：支持词性标注
-- ❌ 缺点：需要编译安装扩展
-- 适用场景：生产环境，检索要求高

-- LIKE 查询：
-- ✅ 优点：不依赖分词，精确匹配
-- ❌ 缺点：无法利用索引（前缀通配符），性能差
-- 适用场景：补充检索，精确匹配
