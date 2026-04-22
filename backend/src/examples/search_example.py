"""
混合检索服务使用示例
"""

import asyncio
from sqlalchemy.ext.asyncio import AsyncSession


async def example_vector_search():
    """向量检索示例"""
    from backend.src.services.embedding import EmbeddingService
    from backend.src.services.vector_search import VectorSearchService
    from backend.src.core.config import settings
    from backend.src.core.database import async_session_maker

    # 初始化嵌入服务
    embedding_service = EmbeddingService(
        api_key=settings.OPENAI_API_KEY,
        api_base=settings.OPENAI_API_BASE,
        model=settings.EMBEDDING_MODEL,
    )

    # 生成查询向量
    query = "如何使用农药进行病虫害防治？"
    query_embedding = await embedding_service.get_embedding(query)

    # 创建数据库会话
    async with async_session_maker() as db_session:
        # 初始化向量检索服务
        vector_service = VectorSearchService(db_session)

        # 执行检索
        results = await vector_service.search_all(
            query_embedding=query_embedding, top_k=5, threshold=settings.MATCH_THRESHOLD
        )

        # 打印结果
        print(f"向量检索结果 (共 {len(results)} 条):")
        for i, result in enumerate(results, 1):
            print(f"\n{i}. 类型: {result['type']}")
            print(f"   分数: {result['score']:.4f}")
            print(f"   文档ID: {result['doc_id']}")
            print(f"   内容: {result['content'][:200]}...")


async def example_keyword_search():
    """关键词检索示例"""
    from backend.src.services.keyword_search import KeywordSearchService
    from backend.src.core.config import settings

    # 初始化关键词检索服务
    keyword_service = KeywordSearchService(settings.ELASTICSEARCH_URL)

    # 执行检索
    query = "农药 病虫害 防治"
    results = await keyword_service.search_all(query=query, top_k=5, min_score=1.0)

    # 打印结果
    print(f"\n关键词检索结果 (共 {len(results)} 条):")
    for i, result in enumerate(results, 1):
        print(f"\n{i}. 类型: {result['type']}")
        print(f"   分数: {result['score']:.2f}")
        print(f"   文档ID: {result['doc_id']}")
        print(f"   内容: {result['content'][:200]}...")

    # 关闭连接
    await keyword_service.close()


async def example_hybrid_search():
    """混合检索示例"""
    from backend.src.services.embedding import EmbeddingService
    from backend.src.services.vector_search import VectorSearchService
    from backend.src.services.keyword_search import KeywordSearchService
    from backend.src.core.config import settings
    from backend.src.core.database import async_session_maker

    query = "如何使用农药进行病虫害防治？"

    # 初始化嵌入服务
    embedding_service = EmbeddingService(
        api_key=settings.OPENAI_API_KEY,
        api_base=settings.OPENAI_API_BASE,
        model=settings.EMBEDD_DING_MODEL,
    )

    # 生成查询向量
    query_embedding = await embedding_service.get_embedding(query)

    # 创建数据库会话
    async with async_session_maker() as db_session:
        # 初始化向量检索服务
        vector_service = VectorSearchService(db_session)

        # 向量检索
        vector_results = await vector_service.search_all(
            query_embedding=query_embedding, top_k=5, threshold=settings.MATCH_THRESHOLD
        )

        # 初始化关键词检索服务
        keyword_service = KeywordSearchService(settings.ELASTICserch_URL)

        # 关键词检索
        keyword_results = await keyword_service.search_all(
            query=query, top_k=5, min_score=1.0
        )

        # 混合检索结果
        from engine.graph import _merge_results

        hybrid_results = _merge_results(vector_results, keyword_results)

        # 打印结果
        print(f"\n混合检索结果 (共 {len(hybrid_results)} 条):")
        for i, result in enumerate(hybrid_results, 1):
            print(f"\n{i}. 类型: {result['type']}")
            print(f"   来源: {result['source']}")
            print(f"   分数: {result['score']:.4f}")
            print(f"   文档ID: {result['doc_id']}")
            print(f"   内容: {result['content'][:200]}...")

        # 关闭连接
        await keyword_service.close()


async def example_indexing():
    """索引示例"""
    from backend.src.services.keyword_search import KeywordSearchService
    from backend.src.core.config import settings

    # 初始化关键词检索服务
    keyword_service = KeywordSearchService(settings.ELASTICsearch_URL)

    # 索引文档分块
    chunk_data = {
        "chunk_id": "chunk-001",
        "doc_id": "doc-001",
        "parent_id": None,
        "content": "农药使用方法：按照说明书的剂量使用，避免过量使用。",
        "chunk_level": 0,
    }

    success = await keyword_service.index_chunk(chunk_data)
    print(f"索引分块: {'成功' if success else '失败'}")

    # 索引图片
    image_data = {
        "img_anchor_id": "IMG-001",
        "doc_id": "doc-001",
        "img_path": "minio://documents/doc-001/images/IMG-001.jpg",
        "summary": "农药使用流程图",
        "detail_desc": "展示了从准备到使用的完整流程",
        "context_text": "在使用农药之前，需要做好准备工作...",
        "img_type": "chart",
    }

    success = await keyword_service.index_image(image_data)
    print(f"索引图片: {'成功' if success else '失败'}")

    # 批量索引
    chunks_batch = [
        {
            "chunk_id": f"chunk-{i:03d}",
            "doc_id": f"doc-{i:03d}",
            "parent_id": None,
            "content": f"文档分块内容 {i}",
            "chunk_level": 0,
        }
        for i in range(1, 11)
    ]

    count = await keyword_service.bulk_index_chunks(chunks_batch)
    print(f"批量索引: 成功 {count} 条")

    # 关闭连接
    await keyword_service.close()


async def main():
    """主函数"""
    print("=" * 60)
    print("混合检索服务使用示例")
    print("=" * 60)

    # 向量检索示例
    print("\n【示例 1: 向量检索】")
    try:
        await example_vector_search()
    except Exception as e:
        print(f"向量检索示例执行失败: {e}")

    # 关键词检索示例
    print("\n【示例 2: 关键词检索】")
    try:
        await example_keyword_search()
    except Exception as e:
        print(f"关键词检索示例执行失败: {e}")

    # 混合检索示例
    print("\n【示例 3: 混合检索】")
    try:
        await example_hybrid_search()
    except Exception as e:
        print(f"混合检索示例执行失败: {e}")

    # 索引示例
    print("\n【示例 4: 索引】")
    try:
        await example_indexing()
    except Exception as e:
        print(f"索引示例执行失败: {e}")

    print("\n" + "=" * 60)
    print("示例执行完成")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
