# PostgreSQL 中文全文检索命令行工具

## 快速开始

### 1. 启动 pg_jieba 测试容器

```bash
# 启动 PostgreSQL + pg_jieba 容器
cd /mnt/Data/projs/AgentProjs/bedtimenews-agent
docker compose -f docker-compose-jieba-test.yml up -d
```

### 2. 运行命令行工具

```bash
# 使用虚拟环境中的 Python
.venv/bin/python test/search_cli.py
```

## 使用说明

### 交互模式

运行后进入交互模式，可以连续执行多次搜索：

```
🔍 搜索 > 农药制剂
```

### 可用命令

| 命令 | 说明 | 示例 |
|------|------|------|
| `[关键字]` | 执行全文检索 | `农药制剂` |
| `count [关键字]` | 查看匹配记录数 | `count 农药` |
| `tokenize [文本]` | 预览分词效果 | `tokenize 农药制剂加工方法` |
| `limit [数量]` | 设置返回结果数量 | `limit 5` |
| `help` | 显示帮助信息 | `help` |
| `quit` / `exit` | 退出程序 | `quit` |

### 使用示例

```bash
# 启动工具
.venv/bin/python test/search_cli.py

# 搜索「农药」
🔍 搜索 > 农药

# 查看有多少条匹配记录
🔍 搜索 > count 农药
📊 找到 368 条匹配记录

# 查看分词效果
🔍 搜索 > tokenize 农药制剂加工方法
📝 分词结果：'农药':1 '制剂':2 '加工':3 '方法':4

# 设置返回结果数量
🔍 搜索 > limit 3
✓ 返回结果数量已设置为：3

# 退出
🔍 搜索 > quit
👋 再见!
```

## 输出说明

### 检索结果格式

```
[1] 
┌─────────────────────────────────────────────────────────────────────
│ 相关度：0.7532
│ Chunk ID: cd0a1634-9781-41bf-893b-efc829b6bdb7
│ 
│ 1.6 我国农药制剂加工发展概况及展望 018 1.6.1 农药制剂发展简史...
└─────────────────────────────────────────────────────────────────────
```

- **相关度**: 检索结果与查询的相关性分数 (0-1，越高越相关)
- **Chunk ID**: 文档块唯一标识
- **内容预览**: 显示前 200 字符

### 分词结果格式

```
📝 分词结果：'农药':1 '制剂':2 '加工':3 '方法':4
```

- 每个词后面的数字是词在文本中的位置
- 分词使用 `jiebacfg` 配置 (混合分词模式)

## 配置说明

### 数据库配置

在 `search_cli.py` 中修改：

```python
DB_CONFIG = {
    "host": "localhost",
    "port": 5434,  # pg_jieba 测试容器端口
    "dbname": "jieba_test_db",
    "user": "postgres",
    "password": "postgres",
}
```

### 检索配置

```python
# 使用 jiebacfg 配置 (混合分词模式)
SEARCH_CONFIG = "jiebacfg"

# 默认返回结果数量
DEFAULT_LIMIT = 10

# 内容预览长度
PREVIEW_LENGTH = 200
```

## 高级用法

### 1. 管道输入 (非交互模式)

```bash
# 单次查询
echo "农药制剂" | .venv/bin/python test/search_cli.py

# 多个命令
echo -e "农药\nlimit 3\n水分散粒剂\nquit" | .venv/bin/python test/search_cli.py
```

### 2. 组合查询

```bash
# 使用 AND 查询 (自动)
🔍 搜索 > 农药 制剂
# 等价于：'农药' AND '制剂'

# 使用 OR 查询 (需要使用 to_tsquery)
# 需要修改代码支持
```

### 3. 短语搜索

```bash
# 精确匹配短语
🔍 搜索 > "农药制剂"
# 会匹配连续的「农药制剂」
```

## 故障排查

### 问题 1: 连接失败

```
❌ 连接失败：connection refused
```

**解决方案**: 确保容器已启动
```bash
docker compose -f docker-compose-jieba-test.yml up -d
docker ps | grep pesticide-jieba-test
```

### 问题 2: 未找到匹配记录

```
❌ 未找到匹配记录
```

**可能原因**:
1. 数据库中没有数据
2. 分词配置不正确
3. 关键字不在文档中

**解决方案**:
```bash
# 检查数据量
docker exec pesticide-jieba-test psql -U postgres -d jieba_test_db \
  -c "SELECT COUNT(*) FROM doc_chunks_jieba;"

# 测试分词
docker exec pesticide-jieba-test psql -U postgres -d jieba_test_db \
  -c "SELECT to_tsvector('jiebacfg', '农药制剂');"
```

### 问题 3: 分词效果不好

**解决方案**: 添加自定义词典

```bash
# 编辑用户词典
docker exec -it pesticide-jieba-test bash
echo "自定义词 n" >> /usr/share/postgresql/17/tsearch_data/jieba_user.dict

# 重新加载词典
docker exec pesticide-jieba-test psql -U postgres -d jieba_test_db \
  -c "SELECT jieba_reload_dict();"
```

## 性能优化

### 1. 限制结果数量

```bash
# 只获取前 N 条结果
🔍 搜索 > limit 5
🔍 搜索 > 农药
```

### 2. 使用精确查询

```bash
# 短语匹配 (更精确，但可能结果更少)
🔍 搜索 > "农药制剂"
```

### 3. 索引维护

```bash
# 定期更新统计信息
docker exec pesticide-jieba-test psql -U postgres -d jieba_test_db \
  -c "ANALYZE doc_chunks_jieba;"
```

## 扩展开发

### 添加新的搜索模式

在 `Searcher` 类中添加方法：

```python
def search_or(self, query: str) -> List[Tuple]:
    """OR 查询"""
    with self.conn.cursor() as cur:
        # 使用 to_tsquery 支持 OR 操作符
        query_or = query.replace(' ', ' | ')
        cur.execute(f"""
            SELECT chunk_id, content, ts_rank_cd(...)
            WHERE content_tsv @@ to_tsquery(%s, %s)
        """, (SEARCH_CONFIG, query_or))
        return cur.fetchall()
```

### 添加高亮显示

```python
def highlight_result(content: str, keywords: str) -> str:
    """在结果中高亮关键字"""
    import re
    for word in keywords.split():
        content = re.sub(
            word,
            f'\033[1;31m{word}\033[0m',  # 红色高亮
            content,
            flags=re.IGNORECASE
        )
    return content
```

## 参考资料

- [PostgreSQL 全文检索文档](https://www.postgresql.org/docs/current/textsearch.html)
- [pg_jieba GitHub](https://github.com/jaiminpan/pg_jieba)
- [结巴分词文档](https://github.com/yanyiwu/cppjieba)
