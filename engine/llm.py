"""
LLM 配置和调用

直接从环境变量读取配置
"""
import os
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage


def get_llm(stream: bool = True):
    """
    获取 LLM 实例

    Args:
        stream: 是否流式输出

    Returns:
        LLM 实例
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY 环境变量未设置")
    
    base_url = os.environ.get("OPENAI_API_BASE", "https://api.openai.com/v1")
    model = os.environ.get("GENERATION_MODEL", "gpt-4o-mini")
    temperature = float(os.environ.get("LLM_TEMPERATURE", "0.7"))
    max_tokens = int(os.environ.get("LLM_MAX_TOKENS", "2048"))
    
    return ChatOpenAI(
        model=model,
        temperature=temperature,
        streaming=stream,
        api_key=api_key,
        base_url=base_url,
        max_tokens=max_tokens,
    )


async def stream_llm_response(messages: list):
    """
    流式调用 LLM

    Args:
        messages: 消息列表 [{"role": "user", "content": "..."}]

    Yields:
        LLM 生成的 token
    """
    llm = get_llm()

    # 转换为 LangChain 消息格式
    lc_messages = []
    for msg in messages:
        if isinstance(msg, str):
            lc_messages.append(HumanMessage(content=msg))
        elif msg['role'] == 'user':
            lc_messages.append(HumanMessage(content=msg['content']))
        elif msg['role'] == 'assistant':
            lc_messages.append(AIMessage(content=msg['content']))
        elif msg['role'] == 'system':
            lc_messages.append(SystemMessage(content=msg['content']))

    # 流式调用
    async for token in llm.astream(lc_messages):
        yield token.content
