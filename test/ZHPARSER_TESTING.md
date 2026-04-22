# PostgreSQL 中文全文检索方案

## 方案概述

本文档说明使用 PostgreSQL tsvector + zhparser 实现中文全文检索的方案。

## 目录结构

```
bedtimenews-agent/
├── docker-compose-zhparser-test.yml    # zhparser 测试用 docker-compose 配置
├── containers/
│   └── postgres-zhparser/
│       └── Dockerfile                  # 带 zhparser 的 PostgreSQL 镜像
└── test/
    ├── test_zhparser_retrieval.py      # 完整测试脚本 (需 docker-compose 启动)
    └── test_zhparser_simple.py         # simple 配置测试脚本 (使用现有数据库)
```

## 方案对比

### 方案一：使用 zhparser 扩展（推荐）

**优点：**
- 支持中文分词（基于 scws）
- 可以识别词性（名词、动词等）
- 检索精度更高

**缺点：**
- 需要编译安装，依赖较多
- 首次构建镜像时间较长（约 5-10 分钟）

**使用方法：**

```bash
# 1. 构建并启动带 zhparser 的 PostgreSQL 容器
docker-compose -f docker-compose-zhparser-test.yml up -d --build

# 2. 运行测试脚本
.venv/bin/python test/test_zhparser_retrieval.py

# 3. 测试完成后停止容器
docker-compose -f docker-compose-zhparser-test.yml down
```

### 方案二：使用 simple 配置（当前可用）

**优点：**
- 无需额外安装扩展
- 直接使用现有 PostgreSQL 容器

**缺点：**
- 中文被当作整体词，不支持细粒度分词
- 检索精度相对较低

**测试结果：**

```bash
# 直接运行测试（使用现有数据库）
.venv/bin/python test/test_zhparser_simple.py
```

测试数据：
- 插入记录：6546 条（子块）
- 检索响应：毫秒级
- 索引大小：约 5MB

## 数据库表结构

```sql
CREATE TABLE doc_chunks_zh (
    chunk_id TEXT PRIMARY KEY,
    content TEXT NOT NULL,
    content_tsv TSVECTOR,              -- tsvector 列
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- GIN 索引
CREATE INDEX idx_content_tsv ON doc_chunks_zh USING GIN (content_tsv);
```

## 检索方式

### 1. 基础检索（plainto_tsquery）

```python
# 自动 AND 连接多个词
SELECT * FROM doc_chunks_zh
WHERE content_tsv @@ plainto_tsquery('chinese_zhparser', '农药 制剂');
```

### 2. 精确短语检索（phraseto_tsquery）

```python
# 按顺序匹配短语
SELECT * FROM doc_chunks_zh
WHERE content_tsv @@ phraseto_tsquery('chinese_zhparser', '农药制剂');
```

### 3. 自定义查询（to_tsquery）

```python
# 使用操作符
SELECT * FROM doc_chunks_zh
WHERE content_tsv @@ to_tsquery('chinese_zhparser', '农药 & 制剂');

# OR 查询
SELECT * FROM doc_chunks_zh
WHERE content_tsv @@ to_tsquery('chinese_zhparser', '农药 | 除草剂');
```

### 4. 相关性排序

```python
SELECT chunk_id, content,
       ts_rank_cd(content_tsv, query) AS relevance
FROM doc_chunks_zh,
     plainto_tsquery('chinese_zhparser', '农药制剂') AS query
WHERE content_tsv @@ query
ORDER BY relevance DESC
LIMIT 10;
```

## zhparser 分词测试

```sql
-- 查看分词结果
SELECT * FROM ts_parse('zhparser', '农药制剂加工方法');

-- 预期输出：
-- 农药    (名词)
-- 制剂    (名词)
-- 加工    (动词/名词)
-- 方法    (名词)
```

## 性能优化建议

1. **定期 ANALYZE**
   ```sql
   ANALYZE doc_chunks_zh;
   ```

2. **使用 GIN 索引**
   - 已默认创建
   - 适合读多写少场景

3. **批量插入**
   - 测试脚本使用逐条插入（便于进度显示）
   - 生产环境建议使用 COPY 命令或批量 INSERT

## 配置说明

### Docker Compose 配置

```yaml
services:
  postgres-zhparser:
    build:
      context: ./containers/postgres-zhparser
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
      POSTGRES_DB: zhparser_test_db
    ports:
      - "5433:5432"
```

### Python 配置

```python
DB_CONFIG = {
    "host": "localhost",
    "port": 5433,  # zhparser 测试端口
    "dbname": "zhparser_test_db",
    "user": "postgres",
    "password": "postgres",
}
```

## 故障排查

### 问题 1: zhparser 扩展不可用

```
ERROR: extension "zhparser" is not available
```

**解决方案：**
1. 确保使用带 zhparser 的 Docker 镜像
2. 检查 `shared_preload_libraries` 是否包含 `zhparser`
3. 重启 PostgreSQL 容器

### 问题 2: 检索结果为空

**可能原因：**
- 分词配置不正确
- 索引未更新

**解决方案：**
```sql
-- 重新构建索引
REINDEX INDEX idx_content_tsv;

-- 更新统计信息
ANALYZE doc_chunks_zh;
```

## 下一步计划

1. ✅ 完成基础测试（simple 配置）
2. ⏳ 构建 zhparser Docker 镜像
3. ⏳ 对比两种方案的检索效果
4. ⏳ 集成到生产环境

## 参考资料

- [zhparser GitHub](https://github.com/amutu/zhparser)
- [PostgreSQL 全文检索文档](https://www.postgresql.org/docs/current/textsearch.html)
- [SCWS 中文分词](https://www.xunsearch.com/scws/)
