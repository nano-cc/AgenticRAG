"""
使用 RAG 检索模块的示例

展示如何调用 engine.rag 进行文档检索
"""

import asyncio
from engine.rag import retrieve_documents


async def simple_retrieve_example():
    """
    简单检索示例
    """
    print("=" * 60)
    print("文档检索示例")
    print("=" * 60)

    query = "农药对蜜蜂的影响"
    print(f"查询: {query}\n")

    results = await retrieve_documents(query)

    print(f"检索到 {len(results)} 条结果\n")
    for i, r in enumerate(results, 1):
        print(f"[{i}] Score: {r.get('score', 0):.4f}")
        print(f"    Source: {r.get('source', 'unknown')}")
        print(f"    Content: {r.get('content', '')[:200]}...\n")


async def batch_retrieve_example():
    """
    批量检索示例
    """
    print("=" * 60)
    print("批量检索示例")
    print("=" * 60)

    queries = [
        "杀虫剂的作用机制",
        "杀菌剂的使用方法",
        "除草剂的安全性",
    ]

    for query in queries:
        print(f"查询: {query}")
        results = await retrieve_documents(query)
        print(f"  -> 检索到 {len(results)} 条结果\n")


async def main():
    """
    主函数
    """
    await simple_retrieve_example()
    print("\n" + "=" * 60 + "\n")
    await batch_retrieve_example()


if __name__ == "__main__":
    asyncio.run(main())
