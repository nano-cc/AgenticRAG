"""
测试 Agent Engine 流式输出

用法:
    python test.py
"""

import asyncio
import os

from engine.graph import create_chat_graph

# 设置环境变量（如果没有设置）
if not os.environ.get("OPENAI_API_KEY"):
    os.environ["OPENAI_API_KEY"] = "d14bd847-01f2-420e-b85d-57ac070d76f5"

if not os.environ.get("OPENAI_API_BASE"):
    os.environ["OPENAI_API_BASE"] = "https://ark.cn-beijing.volces.com/api/v3"

if not os.environ.get("GENERATION_MODEL"):
    os.environ["GENERATION_MODEL"] = "doubao-seed-1-8-251228"


def get_node_name(event: dict) -> str:
    """
    从事件中提取节点名称

    LangGraph 事件的节点名称可能在不同的字段中：
    - event["name"] (链/节点名称)
    - event["metadata"]["langgraph_node"] (节点名称)
    - event["metadata"].get("langgraph_node")
    """
    if "metadata" in event:
        metadata = event["metadata"]
        if "langgraph_node" in metadata:
            return metadata["langgraph_node"]

    return event.get("name", "")


async def test_graph_stream():
    """测试 LangGraph 流式输出（使用 stream_events）"""
    print("=" * 50)
    print("测试：LangGraph 流式输出 (stream_events)")
    print("=" * 50)

    # 创建 Graph
    graph = create_chat_graph()

    # 初始状态
    initial_state = {
        "messages": [{"role": "user", "content": "介绍一下llm"}],
        "current_response": "",
    }

    # 定义需要监听流式输出的节点
    target_nodes = {"rag_response", "direct_llm"}

    # 使用 astream_events 获取 token 级别的流式输出
    print("流式输出：", end="", flush=True)
    response_text = ""
    current_node = None

    try:
        async for event in graph.astream_events(initial_state, version="v2"):
            kind = event["event"]

            # 监听特定节点的 LLM token 输出
            if kind == "on_chat_model_stream":
                node_name = get_node_name(event)
                if node_name in target_nodes:
                    token = event["data"]["chunk"].content
                    if token:
                        if current_node != node_name:
                            print(f"\n[{node_name}]: ", end="", flush=True)
                            current_node = node_name
                        print(token, end="", flush=True)
                        response_text += token

            # 监听节点进入（可选：用于调试）
            elif kind == "on_chain_start":
                node_name = get_node_name(event)
                if node_name in target_nodes:
                    print(f"\n>>> 进入节点: {node_name}", end="", flush=True)

            # 监听节点完成（可选：用于调试）
            elif kind == "on_chain_end":
                node_name = get_node_name(event)
                if node_name in target_nodes:
                    print(f"\n>>> 离开节点: {node_name}", end="", flush=True)

        print("\n")
        print(f"完整响应：{response_text}")
        print("=" * 50)

        return response_text

    except Exception as e:
        print(f"\n流式执行失败：{e}")
        import traceback

        traceback.print_exc()

        # 尝试使用 ainvoke（非流式）
        print("\n尝试使用 ainvoke（非流式）:")
        result = await graph.ainvoke(initial_state)
        print(f"完整结果：{result}")
        print("=" * 50)
        return result.get("current_response", "") if isinstance(result, dict) else ""


async def main():
    """主函数"""
    print("\n")
    print("╔" + "=" * 48 + "╗")
    print("║" + " " * 10 + "Agent Engine 流式输出测试" + " " * 10 + "║")
    print("╚" + "=" * 48 + "╝")
    print("\n")

    # 测试 LangGraph 流式输出
    try:
        result = await test_graph_stream()
        if result:
            print(f"\n✅ 测试成功！响应：{result[:50]}...")
        else:
            print("\n❌ 测试失败：没有获取到响应")
    except Exception as e:
        print(f"\n测试失败：{e}")
        import traceback

        traceback.print_exc()

    print("\n")


if __name__ == "__main__":
    asyncio.run(main())
