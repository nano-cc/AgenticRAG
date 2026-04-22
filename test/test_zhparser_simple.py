#!/usr/bin/env python3
"""
测试 PostgreSQL tsvector 中文全文检索方案

使用现有 PostgreSQL 容器 (无需 zhparser)
使用 simple 配置进行中文检索测试
"""

import json
import subprocess
import time
import psycopg2

# ==================== 配置 ====================
# 使用现有 PostgreSQL 容器配置
DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "pesticide_db",
    "user": "postgres_user",
    "password": "postgres_password_secure_2024",
}

JSON_PATH = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/test/doc_chunks.json"
# ====================


def get_connection():
    """获取数据库连接"""
    conn = psycopg2.connect(**DB_CONFIG)
    conn.autocommit = False
    return conn


def create_table(conn):
    """创建文档分块表"""
    with conn.cursor() as cur:
        # 删除旧表
        cur.execute("DROP TABLE IF EXISTS doc_chunks_zh;")
        
        cur.execute("""
            CREATE TABLE doc_chunks_zh (
                chunk_id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                content_tsv TSVECTOR,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        print("✓ 表 doc_chunks_zh 已创建")


def create_fulltext_index(conn, search_config='simple'):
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
        print(f"✓ GIN 索引已创建 (使用 {search_config} 配置)")


def load_json_data(json_path):
    """加载 JSON 文件数据"""
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data


def insert_chunks(conn, chunks, search_config='simple'):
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


def test_keyword_search(conn, keywords, search_config='simple'):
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


def test_ilike_search(conn, keywords):
    """测试 LIKE 模糊查询（作为对比）"""
    print(f"\n🔍 测试 LIKE 查询：{keywords}")
    print("-" * 60)
    
    with conn.cursor() as cur:
        query = """
            SELECT 
                chunk_id,
                LEFT(content, 200) AS content_preview
            FROM doc_chunks_zh
            WHERE content ILIKE %s
            LIMIT 5;
        """
        
        cur.execute(query, (f"%{keywords}%",))
        results = cur.fetchall()
        
        if results:
            print(f"找到 {len(results)} 条匹配记录:\n")
            for i, (chunk_id, preview) in enumerate(results, 1):
                print(f"[{i}] Chunk ID: {chunk_id}")
                print(f"    内容预览：{preview}...")
                print()
        else:
            print("未找到匹配记录")


def test_tsquery_variants(conn, keywords, search_config='simple'):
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


def test_tokenizer(conn, text, search_config='simple'):
    """测试分词效果"""
    print(f"\n🔍 测试 to_tsvector 效果：{text}")
    print("-" * 60)
    
    with conn.cursor() as cur:
        cur.execute(f"SELECT to_tsvector('{search_config}', %s);", (text,))
        result = cur.fetchone()[0]
        print(f"tsvector 结果：{result}")


def analyze_table(conn):
    """分析表以更新统计信息"""
    with conn.cursor() as cur:
        cur.execute("ANALYZE doc_chunks_zh;")
        print("✓ 表统计信息已更新")


def main():
    print("=" * 60)
    print("PostgreSQL 中文全文检索测试 (simple 配置)")
    print("=" * 60)
    
    conn = None
    search_config = 'simple'
    
    try:
        # 1. 连接数据库
        print("\n[1] 连接数据库...")
        conn = get_connection()
        print(f"✓ 已连接到数据库：{DB_CONFIG['dbname']}")
        
        # 2. 创建表
        print("\n[2] 创建数据表...")
        create_table(conn)
        conn.commit()
        
        # 3. 加载并插入数据
        print("\n[3] 加载并插入数据...")
        data = load_json_data(JSON_PATH)
        insert_chunks(conn, data['chunks'], search_config)
        
        # 4. 创建索引
        print("\n[4] 创建全文检索索引...")
        create_fulltext_index(conn, search_config)
        conn.commit()
        
        # 5. 更新统计信息
        print("\n[5] 更新统计信息...")
        analyze_table(conn)
        conn.commit()
        
        # 6. 查看统计
        get_table_stats(conn)
        
        # 7. 测试 tsvector 效果
        print("\n[6] 测试 to_tsvector 效果...")
        test_tokenizer(conn, "农药制剂加工方法", search_config)
        test_tokenizer(conn, "水分散粒剂", search_config)
        
        # 8. 测试检索
        print("\n[7] 测试中文关键字检索 (tsvector)...")
        test_keywords = [
            "农药",
            "制剂",
            "水分散粒剂",
            "乳油",
            "加工",
        ]
        
        for keyword in test_keywords:
            test_keyword_search(conn, keyword, search_config)
        
        # 9. 测试 LIKE 查询对比
        print("\n[8] 测试 LIKE 查询对比...")
        for keyword in ["农药制剂", "水分散粒剂"]:
            test_ilike_search(conn, keyword)
        
        # 10. 测试不同查询方式
        test_tsquery_variants(conn, "农药", search_config)
        
        print("\n" + "=" * 60)
        print("测试完成!")
        print("=" * 60)
        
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
