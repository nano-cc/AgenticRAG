#!/usr/bin/env python3
"""
PostgreSQL + pg_jieba 中文全文检索命令行工具

使用方法:
    python search_cli.py
    
运行后输入关键字进行检索，输入 'quit' 或 'exit' 退出
"""

import sys
import psycopg2
from psycopg2 import sql
from typing import List, Tuple, Optional

# ==================== 配置 ====================
DB_CONFIG = {
    "host": "localhost",
    "port": 5434,  # pg_jieba 测试容器端口
    "dbname": "jieba_test_db",
    "user": "postgres",
    "password": "postgres",
}

# 使用 jiebacfg 配置 (混合分词模式)
SEARCH_CONFIG = "jiebacfg"

# 显示配置
DEFAULT_LIMIT = 10
PREVIEW_LENGTH = 200
# ====================


class Searcher:
    """全文检索器"""
    
    def __init__(self, db_config: dict):
        self.db_config = db_config
        self.conn: Optional[psycopg2.Connection] = None
    
    def connect(self) -> bool:
        """连接数据库"""
        try:
            self.conn = psycopg2.connect(**self.db_config)
            return True
        except Exception as e:
            print(f"❌ 连接失败：{e}")
            return False
    
    def close(self):
        """关闭连接"""
        if self.conn:
            self.conn.close()
    
    def search(self, query: str, limit: int = DEFAULT_LIMIT) -> List[Tuple]:
        """
        执行全文检索
        
        Args:
            query: 搜索关键字
            limit: 返回结果数量
            
        Returns:
            检索结果列表 [(chunk_id, content, relevance), ...]
        """
        if not self.conn:
            return []
        
        with self.conn.cursor() as cur:
            # 使用 plainto_tsquery 进行检索
            sql_query = f"""
                SELECT 
                    chunk_id,
                    content,
                    ts_rank_cd(content_tsv, plainto_tsquery(%s, %s)) AS relevance
                FROM doc_chunks_jieba
                WHERE content_tsv @@ plainto_tsquery(%s, %s)
                ORDER BY relevance DESC
                LIMIT %s;
            """
            
            cur.execute(sql_query, (SEARCH_CONFIG, query, SEARCH_CONFIG, query, limit))
            return cur.fetchall()
    
    def search_count(self, query: str) -> int:
        """获取匹配记录数"""
        if not self.conn:
            return 0
        
        with self.conn.cursor() as cur:
            sql_query = f"""
                SELECT COUNT(*) 
                FROM doc_chunks_jieba
                WHERE content_tsv @@ plainto_tsquery(%s, %s);
            """
            
            cur.execute(sql_query, (SEARCH_CONFIG, query))
            return cur.fetchone()[0]
    
    def preview_tokenizer(self, text: str) -> str:
        """预览分词效果"""
        if not self.conn:
            return ""
        
        with self.conn.cursor() as cur:
            cur.execute(
                f"SELECT to_tsvector(%s, %s);",
                (SEARCH_CONFIG, text)
            )
            result = cur.fetchone()[0]
            return str(result)


def format_result(chunk_id: str, content: str, relevance: float, preview_length: int = PREVIEW_LENGTH) -> str:
    """格式化检索结果"""
    # 清理内容中的换行和多余空格
    content_clean = ' '.join(content.split())
    
    # 截取预览
    if len(content_clean) > preview_length:
        preview = content_clean[:preview_length] + "..."
    else:
        preview = content_clean
    
    return f"""
┌─────────────────────────────────────────────────────────────────────
│ 相关度：{relevance:.4f}
│ Chunk ID: {chunk_id}
│ 
│ {preview}
└─────────────────────────────────────────────────────────────────────
"""


def print_help():
    """打印帮助信息"""
    print("""
╔════════════════════════════════════════════════════════════════════╗
║                      PostgreSQL 中文全文检索                        ║
║                         命令行工具                                  ║
╠════════════════════════════════════════════════════════════════════╣
║  命令说明：                                                          ║
║    [关键字]     - 输入关键字进行检索                                 ║
║    count [关键字] - 查看匹配记录数                                   ║
║    tokenize [文本] - 预览分词效果                                    ║
║    limit [数量]   - 设置返回结果数量 (默认：10)                       ║
║    help          - 显示帮助信息                                     ║
║    quit / exit   - 退出程序                                         ║
╚════════════════════════════════════════════════════════════════════╝
""")


def interactive_mode(searcher: Searcher):
    """交互模式"""
    limit = DEFAULT_LIMIT
    
    print("\n" + "=" * 70)
    print("PostgreSQL + pg_jieba 中文全文检索")
    print("=" * 70)
    print("输入 'help' 查看帮助，输入 'quit' 退出\n")
    
    while True:
        try:
            # 获取用户输入
            user_input = input("🔍 搜索 > ").strip()
            
            if not user_input:
                continue
            
            # 处理命令
            if user_input.lower() in ['quit', 'exit', 'q']:
                print("\n👋 再见!")
                break
            
            if user_input.lower() == 'help':
                print_help()
                continue
            
            # 处理 count 命令
            if user_input.lower().startswith('count '):
                query = user_input[6:].strip()
                if query:
                    count = searcher.search_count(query)
                    print(f"\n📊 找到 {count} 条匹配记录\n")
                continue
            
            # 处理 tokenize 命令
            if user_input.lower().startswith('tokenize '):
                text = user_input[9:].strip()
                if text:
                    result = searcher.preview_tokenizer(text)
                    print(f"\n📝 分词结果：{result}\n")
                continue
            
            # 处理 limit 命令
            if user_input.lower().startswith('limit '):
                try:
                    limit = int(user_input[6:].strip())
                    print(f"✓ 返回结果数量已设置为：{limit}\n")
                except ValueError:
                    print("❌ 请输入有效的数字\n")
                continue
            
            # 执行检索
            print(f"\n🔎 搜索：{user_input}")
            print("-" * 70)
            
            results = searcher.search(user_input, limit)
            
            if results:
                print(f"✓ 找到 {len(results)} 条结果:\n")
                for i, (chunk_id, content, relevance) in enumerate(results, 1):
                    print(f"[{i}] {format_result(chunk_id, content, relevance)}")
            else:
                print("❌ 未找到匹配记录")
            
            print()
            
        except KeyboardInterrupt:
            print("\n\n👋 再见!")
            break
        except Exception as e:
            print(f"\n❌ 错误：{e}\n")


def main():
    """主函数"""
    # 创建检索器
    searcher = Searcher(DB_CONFIG)
    
    # 连接数据库
    if not searcher.connect():
        print("❌ 无法连接数据库，请检查配置")
        sys.exit(1)
    
    try:
        # 进入交互模式
        interactive_mode(searcher)
    finally:
        # 关闭连接
        searcher.close()


if __name__ == "__main__":
    main()
