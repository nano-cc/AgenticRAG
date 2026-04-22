"""
Agent Graph 测试脚本

测试完整的 Agentic RAG 流程：
route → query_gen → rag_retrieval → relevance_check → update_knowledge → sufficiency_check → rag_response
"""

import sys
import os
import asyncio

# 添加项目根目录到 sys.path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)


async def test_full_agent_graph():
    """
    测试完整 Agent Graph 流程
    """
    from engine.graph import create_chat_graph, AgentState

    print("=" * 80)
    print("测试完整 Agent Graph 流程")
    print("=" * 80)

    # 测试查询
    test_queries = [
        "白炭黑的微观形貌是什么？",
    ]

    for query in test_queries:
        print(f"\n{'=' * 80}")
        print(f"用户问题: {query}")
        print(f"{'=' * 80}\n")

        # 创建 Graph
        graph = create_chat_graph()

        # 初始状态
        initial_state: AgentState = {
            "messages": [{"role": "user", "content": query}],
            "current_response": "",
            "session_id": None,
            "needs_retrieval": False,
            "query": "",
            "query_history": [],
            "retry_count": 0,
            "max_retries": 5,
            "merged_results": [],
            "image_merged_results": [],
            "archived_docs": [],
            "archived_images": [],
            "accumulated_knowledge": "",
            "is_sufficient": False,
            "modification_suggestion": "",
        }

        try:
            # 执行 Graph，使用 astream 查看每个节点的输出
            print("[开始执行 Agent Graph]")
            print("-" * 80)

            async for event in graph.astream(initial_state):
                for node_name, node_output in event.items():
                    print(f"\n[节点: {node_name}]")
                    print("-" * 40)

                    if node_name == "route":
                        needs_retrieval = node_output.get("needs_retrieval", False)
                        print(f"  需要检索: {needs_retrieval}")

                    elif node_name == "query_gen":
                        query_text = node_output.get("query", "")
                        retry_count = node_output.get("retry_count", 0)
                        print(f"  生成查询: {query_text}")
                        print(f"  重试次数: {retry_count}")

                    elif node_name == "rag_retrieval":
                        merged_results = node_output.get("merged_results", [])
                        image_results = node_output.get("image_merged_results", [])
                        print(f"  文档检索结果: {len(merged_results)} 条")
                        print(f"  图片检索结果: {len(image_results)} 条")
                        if merged_results:
                            print(f"  最高分文档: {merged_results[0].score:.4f} (ID: {merged_results[0].chunk_id})")
                        if image_results:
                            print(f"  最高分图片: {image_results[0].score:.6f} (ID: {image_results[0].img_anchor_id})")

                    elif node_name == "relevance_check":
                        merged_results = node_output.get("merged_results", [])
                        image_results = node_output.get("image_merged_results", [])
                        print(f"  相关性过滤后 - 文档: {len(merged_results)} 条, 图片: {len(image_results)} 条")

                    elif node_name == "update_knowledge":
                        archived_docs = node_output.get("archived_docs", [])
                        archived_images = node_output.get("archived_images", [])
                        accumulated = node_output.get("accumulated_knowledge", "")
                        print(f"  归档文档: {len(archived_docs)} 篇")
                        print(f"  归档图片: {len(archived_images)} 张")
                        print(f"  知识概括长度: {len(accumulated)} 字")
                        if accumulated:
                            print(f"  知识概括预览: {accumulated[:200]}...")

                    elif node_name == "sufficiency_check":
                        is_sufficient = node_output.get("is_sufficient", False)
                        suggestion = node_output.get("modification_suggestion", "")
                        print(f"  信息充足: {is_sufficient}")
                        if suggestion:
                            print(f"  修改建议: {suggestion}")

                    elif node_name == "rag_response":
                        response = node_output.get("current_response", "")
                        print(f"  生成回答 ({len(response)} 字)")

                    elif node_name in ["direct_llm", "relevance_fallback", "sufficiency_fallback"]:
                        response = node_output.get("current_response", "")
                        print(f"  生成回答 ({len(response)} 字)")

            # 获取最终状态
            print("\n" + "=" * 80)
            print("[最终结果]")
            print("=" * 80)

            final_state = await graph.ainvoke(initial_state)
            response = final_state.get("current_response", "")

            print(f"\n回答内容:\n")
            print(response)

            # 打印归档状态
            print(f"\n{'=' * 80}")
            print("[归档状态]")
            print(f"{'=' * 80}")
            print(f"归档文档: {len(final_state.get('archived_docs', []))} 篇")
            print(f"归档图片: {len(final_state.get('archived_images', []))} 张")
            print(f"查询历史: {len(final_state.get('query_history', []))} 次")
            print(f"重试次数: {final_state.get('retry_count', 0)}")

        except Exception as e:
            print(f"\n✗ Graph 执行失败: {e}")
            import traceback
            traceback.print_exc()


def main():
    """
    主函数
    """
    try:
        asyncio.run(test_full_agent_graph())
    except KeyboardInterrupt:
        print("\n\n测试被用户中断")
    except Exception as e:
        print(f"\n✗ 测试失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
