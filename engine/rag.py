"""
RAG 检索模块 - 提供纯粹的文档检索功能

职责：只负责检索（向量搜索 + 关键词搜索），不涉及任何流程控制
"""

from typing import TypedDict, List
import sys
import os

# 添加项目根目录到 sys.path，使 engine 包可以被导入
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

if True:
    from engine.utils.models import RAGSearchResult


class RAGState(TypedDict):
    """RAG 检索状态"""

    query: str  # 原始查询内容
    rewritten_query: str  # 重写后的查询
    hyde_query: str  # HyDE 生成的假设文档
    vector_results: List[RAGSearchResult]  # 向量检索结果
    keyword_results: List[RAGSearchResult]  # 关键词检索结果
    hyde_results: List[RAGSearchResult]  # HyDE 检索结果
    merged_results: List[RAGSearchResult]  # 合并后的结果（LLM重排）

    # 图片检索结果（单独存储）
    image_summary_results: List[RAGSearchResult]  # summary_vec 检索结果
    image_detail_results: List[RAGSearchResult]   # detail_vec 检索结果
    image_merged_results: List[RAGSearchResult]   # RRF 融合后的图片检索结果


async def rewrite_query_node(state: RAGState):
    """
    查询重写节点 - 使用 LLM 优化查询

    Args:
        state: RAG 状态

    Returns:
        更新后的状态，包含重写后的查询
    """
    from engine.llm import get_llm
    from langchain_core.messages import HumanMessage, SystemMessage
    
    query = state.get("query", "")
    
    if not query:
        return {"rewritten_query": ""}
    
    try:
        llm = get_llm(stream=False)
        
        prompt = f"""你是一个查询优化专家。请将以下用户查询优化为更适合检索的形式。

原始查询：{query}

请遵循以下原则：
1. 提取关键信息和核心概念
2. 去除无关词汇和语气词
3. 保持专业术语和领域词汇
4. 如果有歧义，可以生成多个变体（用 | 分隔）

只返回优化后的查询，不要有其他内容。"""

        response = await llm.ainvoke([
            SystemMessage(content="你是一个查询优化专家。"),
            HumanMessage(content=prompt)
        ])
        
        rewritten_query = response.content.strip()
        print(f"  [查询重写] 原始: {query}")
        print(f"  [查询重写] 优化后: {rewritten_query}")
        
        return {"rewritten_query": rewritten_query}
        
    except Exception as e:
        print(f"查询重写失败: {e}")
        return {"rewritten_query": query}  # Fallback 使用原始查询


async def hyde_node(state: RAGState):
    """
    HyDE (Hypothetical Document Embeddings) 节点 - 生成假设文档

    Args:
        state: RAG 状态

    Returns:
        更新后的状态，包含生成的假设文档
    """
    from engine.llm import get_llm
    from langchain_core.messages import HumanMessage, SystemMessage
    
    query = state.get("rewritten_query", "") or state.get("query", "")
    
    if not query:
        return {"hyde_query": ""}
    
    try:
        llm = get_llm(stream=False)
        
        prompt = f"""你是一个专业的文档撰写专家。请根据以下查询生成一段假设性的文档内容。

查询：{query}

请生成一段 200-300 字的文档内容，这段内容应该是对该查询的可能回答或相关信息。
文档应该包含专业术语和具体细节，就像是从相关知识库中检索到的一样。

只返回文档内容，不要有其他内容。"""

        response = await llm.ainvoke([
            SystemMessage(content="你是一个专业的文档撰写专家。"),
            HumanMessage(content=prompt)
        ])
        
        hyde_text = response.content.strip()
        print(f"  [HyDE] 生成假设文档 ({len(hyde_text)} 字)")
        
        return {"hyde_query": hyde_text}
        
    except Exception as e:
        print(f"HyDE 生成失败: {e}")
        return {"hyde_query": ""}


async def vector_search_node(state: RAGState):
    """
    向量检索节点 - 从PostgreSQL检索（父子索引）

    Args:
        state: RAG 状态

    Returns:
        更新后的状态
    """
    from engine.utils import PostgresClient
    from engine.utils.config import POSTGRES_CONFIGS, DEFAULT_TOP_K
    from engine.embedding.embedding_service import EmbeddingService

    # 优先使用 HyDE 查询，其次使用重写查询，最后使用原始查询
    query = state.get("hyde_query", "") or state.get("rewritten_query", "") or state.get("query", "")

    if not query:
        print("⚠ 查询为空")
        return {"vector_results": []}

    try:
        # 初始化服务
        embedding_service = EmbeddingService()
        pg_client = PostgresClient(POSTGRES_CONFIGS["test"])

        if not pg_client.connect():
            print("✗ PostgreSQL 连接失败")
            return {"vector_results": []}

        # 获取 query 的 embedding
        query_embedding = embedding_service.embed_texts([query])[0]

        # 使用父子索引检索
        results_raw = pg_client.search_chunks_with_parent(
            query_embedding,
            top_k=DEFAULT_TOP_K
        )

        # 转换为 RAGSearchResult 格式
        results = [
            RAGSearchResult.from_chunk(
                chunk_id=r.chunk_id,
                content=r.content,
                score=r.score,
            )
            for r in results_raw
        ]

        # 关闭连接
        pg_client.close()

        return {
            "vector_results": results
        }

    except Exception as e:
        print(f"✗ 向量检索失败: {e}")
        import traceback
        traceback.print_exc()
        return {"vector_results": []}


async def keyword_search_node(state: RAGState):
    """
    关键词检索节点 - 从Elasticsearch检索文档块

    Args:
        state: RAG 状态

    Returns:
        更新后的状态
    """
    from engine.utils import ESClient
    from engine.utils.config import ES_CHUNK_INDEX, DEFAULT_TOP_K

    query = state.get("query", "")

    if not query:
        return {"keyword_results": []}

    try:
        # 初始化 ESClient
        es_client = ESClient()

        if not await es_client.connect():
            print("✗ Elasticsearch 连接失败")
            return {"keyword_results": []}

        # 执行关键词检索
        results_raw = await es_client.search_chunks(
            query=query,
            top_k=DEFAULT_TOP_K,
            min_score=1.0,
        )

        # 转换为 RAGSearchResult 格式
        results = [
            RAGSearchResult.from_chunk(
                chunk_id=r.chunk_id,
                content=r.content,
                score=r.score,
            )
            for r in results_raw
        ]

        # 关闭连接
        await es_client.close()

        return {
            "keyword_results": results
        }

    except Exception as e:
        print(f"关键词检索失败: {e}")
        import traceback
        traceback.print_exc()
        return {"keyword_results": []}


async def merge_results_node(state: RAGState):
    """
    合并检索结果节点（使用 LLM 重排）

    Args:
        state: RAG 状态

    Returns:
        更新后的状态
    """
    from engine.llm import get_llm
    from langchain_core.messages import HumanMessage, SystemMessage
    
    vector_results = state.get("vector_results", [])
    keyword_results = state.get("keyword_results", [])
    
    # 合并所有结果（去重）
    all_results = []
    seen_ids = set()
    
    for result in vector_results + keyword_results:
        chunk_id = result.chunk_id if result.is_chunk() else result.img_anchor_id
        if chunk_id and chunk_id not in seen_ids:
            seen_ids.add(chunk_id)
            all_results.append(result)
    
    if not all_results:
        return {"merged_results": []}
    
    # 构建 LLM 重排提示
    docs_text = "\n\n".join([
        f"文档 {i+1}:\n{r.content or ''}"
        for i, r in enumerate(all_results[:10])  # 最多取10个文档
    ])
    
    query = state.get("query", "")
    
    prompt = f"""你是一个专业的文档相关性评估助手。请评估以下文档与查询的相关性，并返回排序结果。

查询：{query}

文档列表：
{docs_text}

请按照以下JSON格式返回结果（相关性得分0-100，按得分降序排列）：
{{
  "ranked_docs": [
    {{"index": 文档编号(1-based), "score": 相关性得分, "reason": "简短理由"}},
    ...
  ]
}}

只返回JSON，不要有其他内容。"""

    try:
        llm = get_llm(stream=False)
        response = await llm.ainvoke([
            SystemMessage(content="你是一个专业的文档相关性评估助手。"),
            HumanMessage(content=prompt)
        ])
        
        # 解析 LLM 响应
        import json
        response_text = response.content.strip()
        if response_text.startswith("```json"):
            response_text = response_text[7:-3]
        elif response_text.startswith("```"):
            response_text = response_text[3:-3]
        
        ranking_data = json.loads(response_text)
        ranked_docs = ranking_data.get("ranked_docs", [])
        
        # 根据 LLM 排序结果构建最终列表
        merged = []
        for item in ranked_docs:
            idx = item.get("index", 0) - 1  # 转换为 0-based
            if 0 <= idx < len(all_results):
                result = all_results[idx]
                # 更新分数为 LLM 给出的相关性得分（归一化到 0-1）
                result.score = item.get("score", 0) / 100.0
                merged.append(result)
        
        return {"merged_results": merged[:10]}
        
    except Exception as e:
        print(f"LLM 重排失败，使用默认排序: {e}")
        # Fallback: 按原始分数排序
        all_results.sort(key=lambda x: x.score, reverse=True)
        return {"merged_results": all_results[:10]}


def create_rag_graph():
    """
    创建 RAG 检索 Graph

    流程：
    rewrite_query → hyde → [vector_search, keyword_search, image_search] (并行)
    [vector_search, keyword_search] → merge_results (LLM重排) → END
    image_search → END

    Returns:
        编译后的 Graph
    """
    from langgraph.graph import StateGraph, END

    workflow = StateGraph(RAGState)

    # 添加节点
    workflow.add_node("rewrite_query", rewrite_query_node)
    workflow.add_node("hyde", hyde_node)
    workflow.add_node("vector_search", vector_search_node)
    workflow.add_node("keyword_search", keyword_search_node)
    workflow.add_node("image_search", image_search_node)
    workflow.add_node("merge_results", merge_results_node)

    # 设置入口
    workflow.set_entry_point("rewrite_query")

    # 顺序执行：rewrite_query → hyde
    workflow.add_edge("rewrite_query", "hyde")

    # 并行执行：hyde → [vector_search, keyword_search, image_search]
    workflow.add_edge("hyde", "vector_search")
    workflow.add_edge("hyde", "keyword_search")
    workflow.add_edge("hyde", "image_search")

    # 合并：[vector_search, keyword_search] → merge_results
    workflow.add_edge(["vector_search", "keyword_search"], "merge_results")
    
    # merge_results 和 image_search 都指向 END
    workflow.add_edge("merge_results", END)
    workflow.add_edge("image_search", END)

    return workflow.compile()


async def retrieve_documents(query: str) -> RAGState:
    """
    检索文档和图片 - 对外接口

    Args:
        query: 查询内容

    Returns:
        完整的 RAGState，包含：
        - query: 原始查询
        - rewritten_query: 重写后的查询
        - hyde_query: HyDE 生成的假设文档
        - vector_results: 向量检索结果
        - keyword_results: 关键词检索结果
        - merged_results: LLM重排后的文档结果
        - image_summary_results: summary_vec 图片检索结果
        - image_detail_results: detail_vec 图片检索结果
        - image_merged_results: RRF 融合后的图片检索结果
    """
    graph = create_rag_graph()

    initial_state: RAGState = {
        "query": query,
        "rewritten_query": "",
        "hyde_query": "",
        "vector_results": [],
        "keyword_results": [],
        "hyde_results": [],
        "merged_results": [],
        "image_summary_results": [],
        "image_detail_results": [],
        "image_merged_results": [],
    }

    try:
        final_state = await graph.ainvoke(initial_state)
        return final_state
    except Exception as e:
        print(f"检索失败: {e}")
        import traceback

        traceback.print_exc()
        return initial_state


async def main():
    """
    测试入口
    """
    import asyncio

    query = "白炭黑的微观形貌"
    print(f"查询: {query}\n")

    # 获取完整的检索状态
    rag_state = await retrieve_documents(query)

    # 打印文档检索结果
    print("="*80)
    print("【文档检索结果】")
    print("="*80)
    
    merged_results = rag_state.get("merged_results", [])
    print(f"\n✓ LLM重排后文档: {len(merged_results)} 条\n")
    
    for i, r in enumerate(merged_results, 1):
        print(f"[{i}] Score: {r.score:.4f}")
        print(f"    Chunk ID: {r.chunk_id or ''}")
        print(f"    Type: {r.result_type.value}")
        content = r.content or ''
        if len(content) > 200:
            print(f"    Content: {content[:200]}...\n")
        else:
            print(f"    Content: {content}\n")
    
    # 打印图片检索结果
    print("="*80)
    print("【图片检索结果】")
    print("="*80)
    
    image_results = rag_state.get("image_merged_results", [])
    print(f"\n✓ RRF融合后图片: {len(image_results)} 条\n")
    
    for i, r in enumerate(image_results, 1):
        print(f"[{i}] RRF Score: {r.score:.6f}")
        print(f"    图片路径: {r.img_path}")
        if r.img_anchor_id:
            print(f"    锚点ID: {r.img_anchor_id}")
        if r.summary:
            print(f"    概述: {r.summary[:100]}...")
        print()
    
    # 返回完整状态供外部使用
    return rag_state


async def test_keyword_search_only():
    """
    单独测试关键字检索节点
    """
    print("=" * 80)
    print("测试关键字检索节点")
    print("=" * 80)

    test_queries = [
        "农药制剂",
        "白炭黑",
    ]

    for query in test_queries:
        print(f"\n{'=' * 80}")
        print(f"查询: {query}")
        print(f"{'=' * 80}")

        # 构造状态
        state: RAGState = {
            "query": query,
            "vector_results": [],
            "keyword_results": [],
            "merged_results": [],
            "image_summary_results": [],
            "image_detail_results": [],
            "image_merged_results": [],
        }

        # 执行检索
        result = await keyword_search_node(state)

        keyword_results = result.get("keyword_results", [])

        if not keyword_results:
            print("✗ 未检索到结果")
            continue

        print(f"\n✓ 检索到 {len(keyword_results)} 条结果\n")

        # 打印结果
        for i, r in enumerate(keyword_results, 1):
            print(f"[{i}] Score: {r.score:.2f}")
            print(f"    Type: {r.result_type.value}")
            print(f"    Chunk ID: {r.chunk_id or ''}")
            content = r.content or ''
            print(f"    Content: {content[:150]}...")
            print()


# ==================== 图片 RRF 融合检索 ====================

def calculate_rrf(rank_lists: List[List[RAGSearchResult]], k: int = 60) -> List[RAGSearchResult]:
    """
    计算 RRF (Reciprocal Rank Fusion) 融合排序

    RRF 公式：RRF(d) = Σ(1 / (k + rank_i(d)))
    其中 k 是常数（默认60），rank_i(d) 是文档 d 在第 i 个列表中的排名

    Args:
        rank_lists: 多个排序列表（每个列表是 RAGSearchResult 列表）
        k: RRF 常数，默认 60

    Returns:
        融合后的排序列表（按 RRF 分数降序）
    """
    from engine.utils.config import RRF_K

    rrf_k = k if k != 60 else RRF_K
    rrf_scores = {}
    img_map = {}  # 保存 img_anchor_id 到结果的映射

    for rank_list in rank_lists:
        for rank, result in enumerate(rank_list, 1):
            # 使用 img_anchor_id 作为唯一标识
            img_id = result.img_anchor_id or result.img_path
            if img_id not in rrf_scores:
                rrf_scores[img_id] = 0.0
                img_map[img_id] = result
            rrf_scores[img_id] += 1.0 / (rrf_k + rank)

    # 按 RRF 分数降序排序
    sorted_img_ids = sorted(
        rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)

    # 构建最终结果列表，更新分数
    fused_results = []
    for img_id in sorted_img_ids:
        result = img_map[img_id]
        # 创建新结果，更新 RRF 分数
        fused_result = RAGSearchResult(
            result_type=result.result_type,
            score=rrf_scores[img_id],
            img_id=result.img_id,
            img_anchor_id=result.img_anchor_id,
            img_path=result.img_path,
            summary=result.summary,
            detail_desc=result.detail_desc,
        )
        fused_results.append(fused_result)

    return fused_results


async def image_search_node(state: RAGState):
    """
    图片检索节点 - 使用 RRF 融合 summary_vec 和 detail_vec 的检索结果

    Args:
        state: RAG 状态

    Returns:
        更新后的状态，包含 RRF 融合后的图片检索结果
    """
    from engine.utils import PostgresClient
    from engine.utils.config import POSTGRES_CONFIGS, DEFAULT_IMAGE_TOP_K
    from engine.embedding.embedding_service import EmbeddingService

    query = state.get("query", "")

    if not query:
        return {
            "image_summary_results": [],
            "image_detail_results": [],
            "image_merged_results": []
        }

    try:
        # 初始化服务
        embedding_service = EmbeddingService()
        pg_client = PostgresClient(POSTGRES_CONFIGS["test"])

        if not pg_client.connect():
            print("✗ PostgreSQL 连接失败")
            return {
                "image_summary_results": [],
                "image_detail_results": [],
                "image_merged_results": []
            }

        # 获取 query 的 embedding
        query_embedding = embedding_service.embed_texts([query])[0]

        # 分别检索 summary_vec 和 detail_vec
        max_k = DEFAULT_IMAGE_TOP_K

        # 检索 summary_vec
        summary_results_raw = pg_client.search_images_context(
            query_embedding, top_k=max_k, vec_type="summary"
        )
        summary_results = [
            RAGSearchResult.from_image(
                img_path=r.img_path,
                img_anchor_id=r.img_anchor_id,
                score=r.score,
                summary=r.summary,
                detail_desc=r.detail_desc,
            )
            for r in summary_results_raw
        ]

        # 检索 detail_vec
        detail_results_raw = pg_client.search_images_context(
            query_embedding, top_k=max_k, vec_type="detail"
        )
        detail_results = [
            RAGSearchResult.from_image(
                img_path=r.img_path,
                img_anchor_id=r.img_anchor_id,
                score=r.score,
                summary=r.summary,
                detail_desc=r.detail_desc,
            )
            for r in detail_results_raw
        ]

        # RRF 融合
        fused_results = calculate_rrf([summary_results, detail_results])

        # 关闭连接
        pg_client.close()

        return {
            "image_summary_results": summary_results,
            "image_detail_results": detail_results,
            "image_merged_results": fused_results,
        }

    except Exception as e:
        print(f"图片检索失败: {e}")
        import traceback
        traceback.print_exc()
        return {
            "image_summary_results": [],
            "image_detail_results": [],
            "image_merged_results": []
        }


async def retrieve_images(query: str, top_k: int = 10) -> List[RAGSearchResult]:
    """
    检索图片 - 对外接口（使用 RRF 融合）

    Args:
        query: 查询内容
        top_k: 返回结果数量

    Returns:
        RRF 融合后的图片结果列表
    """
    try:
        # 初始化状态
        initial_state: RAGState = {
            "query": query,
            "vector_results": [],
            "keyword_results": [],
            "merged_results": [],
            "image_summary_results": [],
            "image_detail_results": [],
            "image_merged_results": [],
        }

        # 执行图片检索
        result = await image_search_node(initial_state)

        # 返回融合结果
        fused_results = result.get("image_merged_results", [])

        # 限制返回数量
        return fused_results[:top_k]

    except Exception as e:
        print(f"图片检索失败: {e}")
        import traceback
        traceback.print_exc()
        return []


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())


async def test_image_retrieval():
    """
    测试图片检索功能（RRF 融合）
    """
    print("="*80)
    print("图片 RRF 融合检索测试")
    print("="*80)

    # 测试查询
    test_queries = [
        "农药对蜜蜂的影响",
        "化肥的使用方法",
        "病虫害防治措施",
    ]

    for query in test_queries:
        print(f"\n{'='*80}")
        print(f"查询: {query}")
        print(f"{'='*80}")

        # 执行检索
        results = await retrieve_images(query, top_k=5)

        if not results:
            print("✗ 未检索到结果")
            continue

        print(f"\n✓ 检索到 {len(results)} 条图片结果\n")

        # 打印结果
        for i, result in enumerate(results, 1):
            print(f"[{i}] RRF Score: {result.score:.6f}")
            print(f"    图片路径: {result.img_path}")
            if result.img_anchor_id:
                print(f"    锚点ID: {result.img_anchor_id}")
            if result.summary:
                print(f"    概述: {result.summary[:100]}...")
            if result.detail_desc:
                print(f"    详细描述: {result.detail_desc[:100]}...")
            print()


def run_image_retrieval_test():
    """
    运行图片检索测试（同步入口）
    """
    import asyncio

    test_queries = [
        "白炭黑",
    ]

    for query in test_queries:
        print(f"\n{'='*80}")
        print(f"测试查询: {query}")
        print(f"{'='*80}")

        try:
            # 创建事件循环
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            # 执行检索
            results = loop.run_until_complete(retrieve_images(query, top_k=5))

            loop.close()

            if not results:
                print("✗ 未检索到结果")
                continue

            print(f"\n✓ 检索到 {len(results)} 条图片结果\n")

            # 打印结果
            for i, result in enumerate(results, 1):
                print(f"[{i}] RRF Score: {result.score:.6f}")
                print(f"    图片路径: {result.img_path}")
                if result.img_anchor_id:
                    print(f"    锚点ID: {result.img_anchor_id}")
                if result.summary:
                    print(f"    概述: {result.summary}")
                if result.detail_desc:
                    print(f"    详细描述: {result.detail_desc[:150]}...")
                print()

        except Exception as e:
            print(f"✗ 测试失败: {e}")
            import traceback
            traceback.print_exc()


async def test_vector_search_node():
    """
    测试向量检索节点（父子索引）
    """
    print("="*80)
    print("向量检索节点测试（父子索引）")
    print("="*80)
    
    # 测试查询
    test_queries = [
        "白炭黑的微观形貌",
        "农药对蜜蜂的影响",
        "高岭土的特性",
    ]
    
    for query in test_queries:
        print(f"\n{'='*80}")
        print(f"查询: {query}")
        print(f"{'='*80}")
        
        # 构造状态
        state: RAGState = {
            "query": query,
            "vector_results": [],
            "keyword_results": [],
            "merged_results": [],
            "image_summary_results": [],
            "image_detail_results": [],
            "image_merged_results": [],
        }
        
        # 执行检索
        result = await vector_search_node(state)
        
        vector_results = result.get("vector_results", [])
        
        if not vector_results:
            print("✗ 未检索到结果")
            continue
        
        print(f"\n✓ 检索到 {len(vector_results)} 条文档块结果\n")
        
        # 打印结果
        for i, r in enumerate(vector_results, 1):
            print(f"[{i}] Score: {r.score:.4f}")
            print(f"    Chunk ID: {r.chunk_id or ''}")
            print(f"    Type: {r.result_type.value}")
            content = r.content or ''
            if len(content) > 200:
                print(f"    Content: {content[:200]}...")
            else:
                print(f"    Content: {content}")
            print()


def run_vector_search_test():
    """
    运行向量检索测试（同步入口）
    """
    import asyncio
    
    test_queries = [
        "白炭黑的微观形貌",
    ]
    
    for query in test_queries:
        print(f"\n{'='*80}")
        print(f"测试查询: {query}")
        print(f"{'='*80}")
        
        try:
            # 创建事件循环
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            # 构造状态
            state: RAGState = {
                "query": query,
                "vector_results": [],
                "keyword_results": [],
                "merged_results": [],
                "image_summary_results": [],
                "image_detail_results": [],
                "image_merged_results": [],
            }
            
            # 执行检索
            result = loop.run_until_complete(vector_search_node(state))
            
            loop.close()
            
            vector_results = result.get("vector_results", [])
            
            if not vector_results:
                print("✗ 未检索到结果")
                continue
            
            print(f"\n✓ 检索到 {len(vector_results)} 条文档块结果\n")
            
            # 打印结果
            for i, r in enumerate(vector_results, 1):
                print(f"[{i}] Score: {r.score:.4f}")
                print(f"    Chunk ID: {r.chunk_id or ''}")
                print(f"    Type: {r.result_type.value}")
                content = r.content or ''
                if len(content) > 300:
                    print(f"    Content: {content[:300]}...")
                else:
                    print(f"    Content: {content}")
                print()
                
        except Exception as e:
            print(f"✗ 测试失败: {e}")
            import traceback
            traceback.print_exc()


async def test_full_graph():
    """
    测试完整 Graph 运行（包含查询重写、HyDE、并行检索、LLM重排）
    """
    print("="*80)
    print("测试完整 RAG Graph（查询重写 + HyDE + 并行检索 + LLM重排）")
    print("="*80)
    
    test_queries = [
        "白炭黑的微观形貌",
    ]
    
    for query in test_queries:
        print(f"\n{'='*80}")
        print(f"查询: {query}")
        print(f"{'='*80}\n")
        
        # 创建 graph
        graph = create_rag_graph()
        
        # 初始状态
        initial_state: RAGState = {
            "query": query,
            "rewritten_query": "",
            "hyde_query": "",
            "vector_results": [],
            "keyword_results": [],
            "hyde_results": [],
            "merged_results": [],
            "image_summary_results": [],
            "image_detail_results": [],
            "image_merged_results": [],
        }
        
        try:
            # 执行 graph，使用 astream 查看每个节点的输出
            print("\n[开始执行 Graph]")
            print("-"*80)
            
            async for event in graph.astream(initial_state):
                for node_name, node_output in event.items():
                    print(f"\n[节点: {node_name}]")
                    print("-"*40)
                    
                    if node_name == "rewrite_query":
                        print(f"  重写查询: {node_output.get('rewritten_query', '')}")
                    
                    elif node_name == "hyde":
                        hyde_text = node_output.get('hyde_query', '')
                        if hyde_text:
                            print(f"  HyDE 文档 ({len(hyde_text)} 字):")
                            print(f"  {hyde_text[:200]}...")
                        else:
                            print("  HyDE 生成失败")
                    
                    elif node_name == "vector_search":
                        vector_results = node_output.get('vector_results', [])
                        print(f"  向量检索结果: {len(vector_results)} 条")
                        for i, r in enumerate(vector_results[:3], 1):
                            print(f"    [{i}] Score: {r.score:.4f}, ID: {r.chunk_id}")
                    
                    elif node_name == "keyword_search":
                        keyword_results = node_output.get('keyword_results', [])
                        print(f"  关键词检索结果: {len(keyword_results)} 条")
                        for i, r in enumerate(keyword_results[:3], 1):
                            print(f"    [{i}] Score: {r.score:.2f}, ID: {r.chunk_id}")
                    
                    elif node_name == "image_search":
                        image_results = node_output.get('image_merged_results', [])
                        print(f"  图片检索结果: {len(image_results)} 条")
                        for i, r in enumerate(image_results[:3], 1):
                            print(f"    [{i}] RRF Score: {r.score:.6f}, Path: {r.img_path}")
                    
                    elif node_name == "merge_results":
                        merged_results = node_output.get('merged_results', [])
                        print(f"  LLM重排后结果: {len(merged_results)} 条")
                        for i, r in enumerate(merged_results[:5], 1):
                            print(f"    [{i}] Score: {r.score:.4f}, ID: {r.chunk_id}")
                            content = r.content or ''
                            if len(content) > 150:
                                print(f"         Content: {content[:150]}...")
                            else:
                                print(f"         Content: {content}")
            
            print("\n" + "="*80)
            print("[最终检索结果]")
            print("="*80)
            
            # 获取最终状态
            final_state = await graph.ainvoke(initial_state)
            merged_results = final_state.get("merged_results", [])
            
            if not merged_results:
                print("✗ 未检索到结果")
                continue
            
            print(f"\n✓ 最终检索到 {len(merged_results)} 条结果\n")
            
            for i, r in enumerate(merged_results, 1):
                print(f"[{i}] Score: {r.score:.4f}")
                print(f"    Chunk ID: {r.chunk_id or ''}")
                print(f"    Type: {r.result_type.value}")
                content = r.content or ''
                if len(content) > 300:
                    print(f"    Content: {content[:300]}...")
                else:
                    print(f"    Content: {content}")
                print()
                
        except Exception as e:
            print(f"✗ Graph 执行失败: {e}")
            import traceback
            traceback.print_exc()


def run_full_graph_test():
    """
    运行完整 Graph 测试（同步入口）
    """
    import asyncio
    
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(test_full_graph())
        loop.close()
    except Exception as e:
        print(f"✗ 测试失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    import asyncio

    # 默认运行完整 Graph 测试
    run_full_graph_test()

    # 运行向量检索测试
    # run_vector_search_test()

    # 运行关键字检索测试
    # asyncio.run(test_keyword_search_only())

    # 运行文档检索测试
    # asyncio.run(main())

    # 运行图片检索测试
    # run_image_retrieval_test()
