#!/usr/bin/env python3
"""
测试 PostgreSQL + tsvector + zhparser 中文全文检索方案

使用 Docker Compose 启动带 zhparser 的 PostgreSQL 容器

功能：
1. 启动带 zhparser 的 PostgreSQL 容器
2. 创建测试表和中文分词配置
3. 导入 doc_chunks.json 数据（仅子块）
4. 测试中文关键字检索
"""

import json
import subprocess
import time
import psycopg2
from psycopg2 import sql

# ==================== 配置 ====================
COMPOSE_FILE = "docker-compose-zhparser-test.yml"
CONTAINER_NAME = "pesticide-zhparser-test"

DB_CONFIG = {
    "host": "localhost",
    "port": 5433,
    "dbname": "zhparser_test_db",
    "user": "postgres",
    "password": "postgres",
}

JSON_PATH = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/test/doc_chunks.json"
# ====================


def run_compose_command(cmd, timeout=300):
    """运行 docker-compose 命令"""
    full_cmd = ["docker-compose", "-f", COMPOSE_FILE] + cmd
    result = subprocess.run(full_cmd, capture_output=True, text=True, timeout=timeout)
    return result


def start_postgres():
    """启动 PostgreSQL 容器"""
    print(f"\n[1] 构建并启动 PostgreSQL 容器 (端口 {DB_CONFIG['port']})...")
    
    # 先停止并清理旧容器
    print("  清理旧容器...")
    run_compose_command(["down", "-v", "--remove-orphans"], timeout=60)
    
    # 构建镜像
    print("  构建镜像 (首次需要较长时间)...")
    result = run_compose_command(["build"], timeout=600)
    if result.returncode != 0:
        print(f"❌ 构建失败：{result.stderr}")
        return False
    print("  镜像构建完成")
    
    # 启动容器
    print("  启动容器...")
    result = run_compose_command(["up", "-d"], timeout=60)
    if result.returncode != 0:
        print(f"❌ 启动失败：{result.stderr}")
        return False
    
    print(f"✓ 容器已启动：{CONTAINER_NAME}")
    return True


def wait_for_postgres():
    """等待 PostgreSQL 就绪"""
    print("\n[2] 等待 PostgreSQL 就绪...")
    
    max_attempts = 60
    for i in range(max_attempts):
        try:
            conn = psycopg2.connect(**DB_CONFIG)
            conn.close()
            print("✓ PostgreSQL 已就绪")
            return True
        except Exception as e:
            if i % 10 == 0:
                print(f"  等待中... ({i}/{max_attempts})")
            time.sleep(1)
    
    print("❌ PostgreSQL 启动超时")
    return False


def get_connection():
    """获取数据库连接"""
    conn = psycopg2.connect(**DB_CONFIG)
    conn.autocommit = False
    return conn


def enable_zhparser_extension(conn):
    """启用 zhparser 扩展"""
    with conn.cursor() as cur:
        try:
            cur.execute("CREATE EXTENSION IF NOT EXISTS zhparser;")
            print("✓ zhparser 扩展已启用")
        except Exception as e:
            print(f"⚠ zhparser 扩展不可用：{e}")
            print("  尝试使用 simple 分词作为备选方案...")
            return False
        return True


def create_custom_zhparser_config(conn, use_zhparser=True):
    """创建自定义中文分词配置"""
    with conn.cursor() as cur:
        if use_zhparser:
            # 创建基于 zhparser 的新文本搜索配置
            cur.execute("""
                CREATE TEXT SEARCH CONFIGURATION IF NOT EXISTS chinese_zhparser (PARSER = zhparser);
            """)
            
            # 为中文类型添加分词字典
            cur.execute("""
                ALTER TEXT SEARCH CONFIGURATION chinese_zhparser
                ADD MAPPING FOR n,v,a,i,d,l WITH simple;
            """)
            print("✓ 自定义 zhparser 配置已创建")
        else:
            print("  使用 simple 配置作为备选")


def create_table(conn):
    """创建文档分块表"""
    with conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS doc_chunks_zh (
                chunk_id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                content_tsv TSVECTOR,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        print("✓ 表 doc_chunks_zh 已创建")


def create_fulltext_index(conn, search_config='chinese_zhparser'):
    """创建全文检索索引"""
    with conn.cursor() as cur:
        # 先更新所有行的 content_tsv
        cur.execute(f"""
            UPDATE doc_chunks_zh 
            SET content_tsv = to_tsvector('{search_config}', content);
        """)
        
        # 创建 GIN 索引
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_content_tsv 
            ON doc_chunks_zh USING GIN (content_tsv);
        """)
        print("✓ GIN 索引已创建")


def load_json_data(json_path):
    """加载 JSON 文件数据"""
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data


def insert_chunks(conn, chunks, search_config='chinese_zhparser'):
    """插入分块数据（仅子块，即 parent_id 不为 null 的）"""
    # 过滤出子块（parent_id 不为 null）
    child_chunks = [c for c in chunks if c.get('parent_id') is not None]
    
    print(f"总块数：{len(chunks)}")
    print(f"子块数（parent_id 不为 null）: {len(child_chunks)}")
    
    with conn.cursor() as cur:
        for i, chunk in enumerate(child_chunks):
            cur.execute(f"""
                INSERT INTO doc_chunks_zh (chunk_id, content, content_tsv)
                VALUES (%s, %s, to_tsvector('{search_config}', %s))
                ON CONFLICT (chunk_id) DO NOTHING;
            """, (chunk['chunk_id'], chunk['content'], chunk['content']))
            
            if (i + 1) % 1000 == 0:
                print(f"  已插入 {i + 1}/{len(child_chunks)} 条记录...")
        
        conn.commit()
    
    print(f"✓ 已插入 {len(child_chunks)} 条子块记录")


def get_table_stats(conn):
    """获取表统计信息"""
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM doc_chunks_zh;")
        count = cur.fetchone()[0]
        print(f"\n当前表中共有 {count} 条记录")


def test_keyword_search(conn, keywords, search_config='chinese_zhparser'):
    """测试关键字检索"""
    print(f"\n🔍 搜索关键字：{keywords}")
    print("-" * 60)
    
    with conn.cursor() as cur:
        query = f"""
            SELECT 
                chunk_id,
                LEFT(content, 200) AS content_preview,
                ts_rank_cd(content_tsv, plainto_tsquery('{search_config}', %s)) AS relevance
            FROM doc_chunks_zh
            WHERE content_tsv @@ plainto_tsquery('{search_config}', %s)
            ORDER BY relevance DESC
            LIMIT 5;
        """
        
        cur.execute(query, (keywords, keywords))
        results = cur.fetchall()
        
        if results:
            print(f"找到 {len(results)} 条匹配记录:\n")
            for i, (chunk_id, preview, relevance) in enumerate(results, 1):
                print(f"[{i}] 相关度：{relevance:.4f}")
                print(f"    Chunk ID: {chunk_id}")
                print(f"    内容预览：{preview}...")
                print()
        else:
            print("未找到匹配记录")


def test_tsquery_variants(conn, keywords, search_config='chinese_zhparser'):
    """测试不同的 tsquery 写法"""
    print(f"\n🔍 测试不同查询方式：{keywords}")
    print("-" * 60)
    
    with conn.cursor() as cur:
        # 1. plainto_tsquery
        cur.execute(f"""
            SELECT COUNT(*) FROM doc_chunks_zh 
            WHERE content_tsv @@ plainto_tsquery('{search_config}', %s);
        """, (keywords,))
        plain_count = cur.fetchone()[0]
        print(f"plainto_tsquery 结果数：{plain_count}")
        
        # 2. to_tsquery (AND)
        keywords_and = ' & '.join(keywords.split())
        cur.execute(f"""
            SELECT COUNT(*) FROM doc_chunks_zh 
            WHERE content_tsv @@ to_tsquery('{search_config}', %s);
        """, (keywords_and,))
        ts_count = cur.fetchone()[0]
        print(f"to_tsquery (AND) 结果数：{ts_count}")
        
        # 3. phraseto_tsquery
        cur.execute(f"""
            SELECT COUNT(*) FROM doc_chunks_zh 
            WHERE content_tsv @@ phraseto_tsquery('{search_config}', %s);
        """, (keywords,))
        phrase_count = cur.fetchone()[0]
        print(f"phraseto_tsquery 结果数：{phrase_count}")


def test_zhparser_tokenizer(conn, text):
    """测试 zhparser 分词效果"""
    print(f"\n🔍 测试分词效果：{text}")
    print("-" * 60)
    
    with conn.cursor() as cur:
        try:
            cur.execute("SELECT * FROM ts_parse('zhparser', %s);", (text,))
            tokens = cur.fetchall()
            print("分词结果:")
            for token in tokens:
                print(f"  - {token[0]} (类型：{token[1]})")
        except Exception as e:
            print(f"分词失败：{e}")


def analyze_table(conn):
    """分析表以更新统计信息"""
    with conn.cursor() as cur:
        cur.execute("ANALYZE doc_chunks_zh;")
        print("✓ 表统计信息已更新")


def stop_postgres():
    """停止 PostgreSQL 容器"""
    print("\n停止 PostgreSQL 容器...")
    result = run_compose_command(["down"], timeout=60)
    if result.returncode == 0:
        print("✓ 容器已停止")
    else:
        print(f"停止容器失败：{result.stderr}")


def main():
    print("=" * 60)
    print("PostgreSQL + zhparser 中文全文检索测试")
    print("=" * 60)
    
    conn = None
    use_zhparser = True
    search_config = 'chinese_zhparser'
    
    try:
        # 1. 启动 Docker 容器
        if not start_postgres():
            print("❌ 无法启动 Docker 容器")
            return
        
        # 2. 等待 PostgreSQL 就绪
        if not wait_for_postgres():
            return
        
        # 3. 连接数据库
        print("\n[3] 连接数据库...")
        conn = get_connection()
        print(f"✓ 已连接到数据库：{DB_CONFIG['dbname']}")
        
        # 4. 启用 zhparser 扩展
        print("\n[4] 配置 zhparser...")
        use_zhparser = enable_zhparser_extension(conn)
        if use_zhparser:
            create_custom_zhparser_config(conn, use_zhparser=True)
        else:
            create_custom_zhparser_config(conn, use_zhparser=False)
            search_config = 'simple'
        conn.commit()
        
        # 5. 创建表
        print("\n[5] 创建数据表...")
        create_table(conn)
        conn.commit()
        
        # 6. 加载并插入数据
        print("\n[6] 加载并插入数据...")
        data = load_json_data(JSON_PATH)
        insert_chunks(conn, data['chunks'], search_config)
        
        # 7. 创建索引
        print("\n[7] 创建全文检索索引...")
        create_fulltext_index(conn, search_config)
        conn.commit()
        
        # 8. 更新统计信息
        print("\n[8] 更新统计信息...")
        analyze_table(conn)
        conn.commit()
        
        # 9. 查看统计
        get_table_stats(conn)
        
        # 10. 测试分词效果
        if use_zhparser:
            print("\n[9] 测试 zhparser 分词...")
            test_zhparser_tokenizer(conn, "农药制剂加工方法")
            test_zhparser_tokenizer(conn, "水分散粒剂乳油悬浮剂")
        
        # 11. 测试检索
        print("\n[10] 测试中文关键字检索...")
        test_keywords = [
            "农药制剂",
            "水分散粒剂",
            "乳油 溶剂",
            "加工工艺",
            "质量控制",
        ]
        
        for keyword in test_keywords:
            test_keyword_search(conn, keyword, search_config)
        
        # 12. 测试不同查询方式
        test_tsquery_variants(conn, "农药 制剂", search_config)
        
        print("\n" + "=" * 60)
        print("测试完成!")
        print("=" * 60)
        print(f"\n提示：容器保持运行状态，方便后续测试")
        print(f"停止容器：docker-compose -f {COMPOSE_FILE} down")
        print(f"清理数据：docker-compose -f {COMPOSE_FILE} down -v")
        
    except Exception as e:
        print(f"\n❌ 错误：{e}")
        if conn:
            conn.rollback()
        raise
    finally:
        if conn:
            conn.close()
            print("\n数据库连接已关闭")


if __name__ == "__main__":
    main()
