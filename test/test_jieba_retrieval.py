#!/usr/bin/env python3
"""
测试 PostgreSQL + pg_jieba 中文全文检索方案

使用 Docker Compose 启动带 pg_jieba 的 PostgreSQL 容器
"""

import json
import subprocess
import time
import psycopg2

# ==================== 配置 ====================
COMPOSE_FILE = "docker-compose-jieba-test.yml"
CONTAINER_NAME = "pesticide-jieba-test"

DB_CONFIG = {
    "host": "localhost",
    "port": 5434,
    "dbname": "jieba_test_db",
    "user": "postgres",
    "password": "postgres",
}

JSON_PATH = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/test/doc_chunks.json"
# ====================


def run_compose_command(cmd, timeout=300):
    """运行 docker compose 命令"""
    full_cmd = ["docker", "compose", "-f", COMPOSE_FILE] + cmd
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


def enable_jieba_extension(conn):
    """启用 pg_jieba 扩展"""
    with conn.cursor() as cur:
        try:
            cur.execute("CREATE EXTENSION IF NOT EXISTS pg_jieba;")
            print("✓ pg_jieba 扩展已启用")
            
            # 检查 jiebacfg 配置是否已存在
            cur.execute("""
                SELECT COUNT(*) FROM pg_ts_config WHERE cfgname = 'jiebacfg';
            """)
            if cur.fetchone()[0] == 0:
                # pg_jieba 扩展会自动创建 jiebacfg, jiebaqry, jiebamp, jiebahmm 配置
                print("✓ jieba 配置已由扩展创建")
            else:
                print("✓ jieba 配置已存在")
            return True
        except Exception as e:
            print(f"❌ pg_jieba 扩展不可用：{e}")
            return False


def create_table(conn):
    """创建文档分块表"""
    with conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS doc_chunks_jieba (
                chunk_id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                content_tsv TSVECTOR,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        print("✓ 表 doc_chunks_jieba 已创建")


def create_fulltext_index(conn, search_config='jiebacfg'):
    """创建全文检索索引"""
    with conn.cursor() as cur:
        # 先更新所有行的 content_tsv
        cur.execute(f"""
            UPDATE doc_chunks_jieba 
            SET content_tsv = to_tsvector('{search_config}', content);
        """)
        
        # 创建 GIN 索引
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_content_tsv 
            ON doc_chunks_jieba USING GIN (content_tsv);
        """)
        print(f"✓ GIN 索引已创建 (使用 {search_config} 配置)")


def load_json_data(json_path):
    """加载 JSON 文件数据"""
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data


def insert_chunks(conn, chunks, search_config='jiebacfg'):
    """插入分块数据（仅子块）"""
    child_chunks = [c for c in chunks if c.get('parent_id') is not None]
    
    print(f"总块数：{len(chunks)}")
    print(f"子块数（parent_id 不为 null）: {len(child_chunks)}")
    
    with conn.cursor() as cur:
        for i, chunk in enumerate(child_chunks):
            cur.execute(f"""
                INSERT INTO doc_chunks_jieba (chunk_id, content, content_tsv)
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
        cur.execute("SELECT COUNT(*) FROM doc_chunks_jieba;")
        count = cur.fetchone()[0]
        print(f"\n当前表中共有 {count} 条记录")


def test_keyword_search(conn, keywords, search_config='jiebacfg'):
    """测试关键字检索"""
    print(f"\n🔍 搜索关键字：{keywords}")
    print("-" * 60)
    
    with conn.cursor() as cur:
        query = f"""
            SELECT 
                chunk_id,
                LEFT(content, 200) AS content_preview,
                ts_rank_cd(content_tsv, plainto_tsquery('{search_config}', %s)) AS relevance
            FROM doc_chunks_jieba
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


def test_jieba_tokenizer(conn, text, search_config='jiebacfg'):
    """测试 jieba 分词效果"""
    print(f"\n🔍 测试 jieba 分词：{text}")
    print("-" * 60)
    
    with conn.cursor() as cur:
        # 使用 to_tsvector 查看分词结果
        cur.execute(f"SELECT to_tsvector('{search_config}', %s);", (text,))
        result = cur.fetchone()[0]
        print(f"tsvector 结果：{result}")


def test_tsquery_variants(conn, keywords, search_config='jiebacfg'):
    """测试不同的 tsquery 写法"""
    print(f"\n🔍 测试不同查询方式：{keywords}")
    print("-" * 60)
    
    with conn.cursor() as cur:
        # 1. plainto_tsquery
        cur.execute(f"""
            SELECT COUNT(*) FROM doc_chunks_jieba 
            WHERE content_tsv @@ plainto_tsquery('{search_config}', %s);
        """, (keywords,))
        plain_count = cur.fetchone()[0]
        print(f"plainto_tsquery 结果数：{plain_count}")
        
        # 2. to_tsquery (AND)
        keywords_and = ' & '.join(keywords.split())
        cur.execute(f"""
            SELECT COUNT(*) FROM doc_chunks_jieba 
            WHERE content_tsv @@ to_tsquery('{search_config}', %s);
        """, (keywords_and,))
        ts_count = cur.fetchone()[0]
        print(f"to_tsquery (AND) 结果数：{ts_count}")


def analyze_table(conn):
    """分析表以更新统计信息"""
    with conn.cursor() as cur:
        cur.execute("ANALYZE doc_chunks_jieba;")
        print("✓ 表统计信息已更新")


def main():
    print("=" * 60)
    print("PostgreSQL + pg_jieba 中文全文检索测试")
    print("=" * 60)
    
    conn = None
    search_config = 'jiebacfg'  # 使用 jiebacfg 配置（混合分词模式）
    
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
        
        # 4. 启用 pg_jieba 扩展
        print("\n[4] 配置 pg_jieba...")
        enable_jieba_extension(conn)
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
        print("\n[9] 测试 jieba 分词...")
        test_jieba_tokenizer(conn, "农药制剂加工方法", search_config)
        test_jieba_tokenizer(conn, "水分散粒剂乳油悬浮剂", search_config)
        test_jieba_tokenizer(conn, "中国农药研究与应用全书", search_config)
        
        # 11. 测试检索
        print("\n[10] 测试中文关键字检索...")
        test_keywords = [
            "农药",
            "制剂",
            "农药制剂",
            "水分散粒剂",
            "乳油",
            "加工",
            "应用",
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
