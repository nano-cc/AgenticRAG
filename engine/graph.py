"""
Agent Engine - LangGraph 核心逻辑

支持会话上下文的历史对话 + Agentic RAG

流程控制：
route → query_gen → rag_retrieval → relevance_check → update_knowledge → sufficiency_check → rag_response
        ↑                              ↑
        └──── (不相关/信息不足) ──────┘

状态设计：
- merged_results / image_merged_results: 当前轮次检索结果（临时工作列表，会被原地修改）
- archived_docs / archived_images: 归档的检索知识（累积状态，按 ID 去重）
- accumulated_knowledge: 从归档知识中整合的概括（字符串）
"""

from typing import TypedDict, List, Optional
from .llm import stream_llm_response
from .rag import retrieve_documents
from .utils.models import RAGSearchResult
from langgraph.graph import StateGraph, END


class AgentState(TypedDict):
    """Agent 状态"""

    # === 基础状态 ===
    messages: List[dict]  # 消息历史 [{"role": "user", "content": "..."}]
    current_response: str  # 当前响应内容
    session_id: Optional[str]  # 会话 ID

    # === 检索控制 ===
    needs_retrieval: bool  # 是否需要检索
    query: str  # 当前检索查询
    query_history: List[str]  # 查询历史
    retry_count: int  # 重试计数
    max_retries: int  # 最大重试次数

    # === 当前轮次检索结果（临时工作列表）===
    merged_results: List[RAGSearchResult]  # 当前轮次检索+相关性验证后的文档
    image_merged_results: List[RAGSearchResult]  # 当前轮次检索+相关性验证后的图片

    # === 归档的检索知识（累积状态，去重）===
    archived_docs: List[RAGSearchResult]  # 归档的文档知识（按 chunk_id 去重）
    archived_images: List[RAGSearchResult]  # 归档的图片知识（按 img_anchor_id 去重）

    # === 知识整合 ===
    is_relevant:bool # 上次是否检索到了相关内容
    accumulated_knowledge: str  # 从归档知识中整合的概括（字符串）

    # === 充分性验证 ===
    is_sufficient: bool  # 信息是否充足
    modification_suggestion: str  # 修改建议


def _should_continue_retrieval(state: AgentState) -> str:
    """
    判断是否应该继续检索

    Args:
        state: Agent 状态

    Returns:
        "continue" 或 "stop"
    """
    retry_count = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 5)

    if retry_count >= max_retries:
        return "stop"
    return "continue"


async def route_node(state: AgentState):
    """
    路由节点 - 判断是否需要检索

    Args:
        state: Agent 状态

    Returns:
        更新后的状态
    """
    user_message = state["messages"][-1]["content"]

    prompt = f"""
    请判断以下用户问题是否需要检索外部资料来回答，只需要回答 "true" 或 "false":

    用户问题: {user_message}

    - 如果问题依赖已有知识无法直接回答，例如农药领域相关的专业知识，回答 true
    - 如果是闲聊、问候、简单对话等可以直接回答的问题，回答 false
    """

    response = ""
    async for token in stream_llm_response([{"role": "user", "content": prompt}]):
        response += token

    needs_retrieval = "true" in response.lower()

    return {
        "needs_retrieval": needs_retrieval,
        "retry_count": 0,
        "max_retries": 5,
        "merged_results": [],
        "image_merged_results": [],
        "archived_docs": [],
        "archived_images": [],
        "accumulated_knowledge": "",
        "query_history": [],
        "is_sufficient": False,
        "modification_suggestion": "",
    }


async def query_generation_node(state: AgentState):
    """
    生成检索查询节点

    Args:
        state: Agent 状态

    Returns:
        更新后的状态
    """
    user_message = state["messages"][-1]["content"]
    retry_count = state.get("retry_count", 0)
    query_history = state.get("query_history", [])
    modification_suggestion = state.get("modification_suggestion", "")
    accumulated_knowledge = state.get("accumulated_knowledge", "")
    is_relevant = state.get("is_relevant",True)

    history_str = ""
    if query_history:
        history_str = "历史查询（避免重复生成）:\n" + "\n".join(
            [f"- {q}" for q in query_history]
        )

    knowledge_str = ""
    if accumulated_knowledge:
        knowledge_str = f"\n已累积的知识概括:\n{accumulated_knowledge[:500]}..."

    if not is_relevant:
        prompt = f"""
        原始问题: {user_message}
        {history_str}

        历史查询中最后一条查询没有检索到相应的知识,请换个其他角度生成查询,注意不要与历史查询重复
        """  

    if retry_count > 0 and modification_suggestion:
        prompt = f"""
        原始问题: {user_message}
        {history_str}
        {knowledge_str}
        修改建议: {modification_suggestion}

        请基于以上信息，重新生成一个更准确的检索查询。不要重复历史查询中的内容。
        """
    else:
        prompt = f"""
        用户问题: {user_message}
        {history_str}
        {knowledge_str}

        请生成一个合适的检索查询，用于从知识库中检索相关信息。
        """

    query = ""
    async for token in stream_llm_response([{"role": "user", "content": prompt}]):
        query += token

    new_query_history = query_history.copy()
    new_query_history.append(query.strip())

    return {
        "query": query.strip(),
        "query_history": new_query_history,
        "retry_count": retry_count + 1,
    }


async def rag_retrieval_node(state: AgentState):
    """
    RAG检索节点 - 调用RAG模块进行检索

    Args:
        state: Agent 状态

    Returns:
        更新后的状态
    """
    query = state.get("query", "")

    # 调用 retrieve_documents 获取完整的 RAGState
    rag_state = await retrieve_documents(query)

    # 将结果赋值到 AgentState 的临时工作列表
    return {
        "merged_results": rag_state.get("merged_results", []),
        "image_merged_results": rag_state.get("image_merged_results", []),
    }


async def relevance_check_node(state: AgentState):
    """
    检查检索结果相关性，原地过滤不相关的文档和图片

    Args:
        state: Agent 状态

    Returns:
        更新后的状态（原地修改 merged_results 和 image_merged_results）
    """
    from pydantic import BaseModel, Field
    from langchain_core.output_parsers import PydanticOutputParser
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_openai import ChatOpenAI
    import os

    user_message = state["messages"][-1]["content"]
    merged_results = state.get("merged_results", [])
    image_merged_results = state.get("image_merged_results", [])

    if not merged_results and not image_merged_results:
        return {"merged_results": [], "image_merged_results": []}

    # 构建文档和图片的描述
    results_str = ""
    
    if merged_results:
        results_str += "【文档列表】\n"
        for idx, r in enumerate(merged_results):
            doc_id = r.chunk_id or str(idx)
            content = (r.content or "")[:500]
            results_str += f"文档{idx+1} (ID: {doc_id}):\n{content}\n\n"
    
    if image_merged_results:
        results_str += "【图片列表】\n"
        for idx, r in enumerate(image_merged_results):
            img_id = r.img_anchor_id or str(idx)
            summary = r.summary or ""
            detail = r.detail_desc or ""
            img_path = r.img_path or ""
            results_str += f"图片{idx+1} (ID: {img_id}, 路径: {img_path}):\n概述: {summary}\n详细: {detail[:300]}\n\n"

    class RelevantIndices(BaseModel):
        relevant_doc_indices: List[int] = Field(
            description="相关文档在文档列表中的索引列表（0-based）"
        )
        relevant_image_indices: List[int] = Field(
            description="相关图片在图片列表中的索引列表（0-based）"
        )

    parser = PydanticOutputParser(pydantic_object=RelevantIndices)

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "你是一个文档和图片相关性判断专家。"),
            (
                "user",
                """用户问题: {user_message}

检索到的文档和图片:
{results_str}

请判断以上文档和图片中哪些与用户问题相关。
- 返回相关文档的索引列表（0-based，对应文档1=索引0，文档2=索引1，以此类推）
- 返回相关图片的索引列表（0-based，对应图片1=索引0，图片2=索引1，以此类推）
- 如果没有相关项，返回空列表

{format_instructions}""",
            ),
        ]
    )

    llm = ChatOpenAI(
        model=os.environ.get("GENERATION_MODEL", "gpt-4o-mini"),
        temperature=0.3,
        api_key=os.environ.get("OPENAI_API_KEY"),
        base_url=os.environ.get(
            "OPENAI_API_BASE", "https://api.openai.com/v1"),
    )

    chain = prompt | llm | parser

    try:
        result = await chain.ainvoke(
            {
                "user_message": user_message,
                "results_str": results_str,
                "format_instructions": parser.get_format_instructions(),
            }
        )
        
        # 原地过滤
        relevant_doc_indices = result.relevant_doc_indices
        relevant_image_indices = result.relevant_image_indices
        
        filtered_docs = [merged_results[i] for i in relevant_doc_indices if 0 <= i < len(merged_results)]
        filtered_images = [image_merged_results[i] for i in relevant_image_indices if 0 <= i < len(image_merged_results)]
        
        return {
            "merged_results": filtered_docs,
            "image_merged_results": filtered_images,
        }
    except Exception as e:
        print(f"相关性检查失败: {e}")
        return {"merged_results": [], "image_merged_results": []}


async def update_knowledge_node(state: AgentState):
    """
    知识更新节点 - 将当前轮次的相关结果归档，并整合知识

    Args:
        state: Agent 状态

    Returns:
        更新后的状态
    """
    from pydantic import BaseModel, Field
    from langchain_core.output_parsers import PydanticOutputParser
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_openai import ChatOpenAI
    import os

    merged_results = state.get("merged_results", [])
    image_merged_results = state.get("image_merged_results", [])
    archived_docs = state.get("archived_docs", [])
    archived_images = state.get("archived_images", [])
    accumulated_knowledge = state.get("accumulated_knowledge", "")

    # 步骤 1：归档文档（去重合并）
    existing_chunk_ids = {doc.chunk_id for doc in archived_docs if doc.chunk_id}
    new_docs = []
    for doc in merged_results:
        if doc.chunk_id and doc.chunk_id not in existing_chunk_ids:
            archived_docs.append(doc)
            new_docs.append(doc)
    
    # 步骤 2：归档图片（去重合并）
    existing_img_ids = {img.img_anchor_id for img in archived_images if img.img_anchor_id}
    new_images = []
    for img in image_merged_results:
        if img.img_anchor_id and img.img_anchor_id not in existing_img_ids:
            archived_images.append(img)
            new_images.append(img)

    # 步骤 3：整合知识
    if not new_docs and not new_images and accumulated_knowledge:
        # 没有新内容，保持原样
        return {
            "archived_docs": archived_docs,
            "archived_images": archived_images,
            "accumulated_knowledge": accumulated_knowledge,
        }

    # 构建新知识整合提示
    new_docs_content = ""
    if new_docs:
        new_docs_content = "【新增文档】\n" + "\n".join([
            f"文档 (ID: {r.chunk_id}):\n{r.content or ''}"
            for r in new_docs
        ])
    
    if new_images:
        new_docs_content += "\n\n【新增图片】\n" + "\n".join([
            f"图片 (ID: {r.img_anchor_id}, 路径: {r.img_path}):\n概述: {r.summary or ''}\n详细: {r.detail_desc or ''}"
            for r in new_images
        ])

    class KnowledgeUpdate(BaseModel):
        updated_knowledge: str = Field(description="更新后的完整知识概括，整合旧知识和新内容")

    from langchain_core.output_parsers import PydanticOutputParser
    from langchain_core.prompts import ChatPromptTemplate

    parser = PydanticOutputParser(pydantic_object=KnowledgeUpdate)

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "你是一个知识整合专家。"),
            (
                "user",
                """用户问题: {user_message}

之前累积的知识概括:
{accumulated_knowledge}

新检索到的内容:
{new_docs_content}

请将新内容与已有知识整合，形成完整的知识概括。要求：
1. 保留所有重要信息
2. 按主题组织内容
3. 注明文档和图片的来源（使用 chunk_id 和 img_anchor_id）
4. 如果有冲突，以最新信息为准
5. 保持条理清晰，便于后续回答使用

{format_instructions}""",
            ),
        ]
    )

    llm = ChatOpenAI(
        model=os.environ.get("GENERATION_MODEL", "gpt-4o-mini"),
        temperature=0.3,
        api_key=os.environ.get("OPENAI_API_KEY"),
        base_url=os.environ.get(
            "OPENAI_API_BASE", "https://api.openai.com/v1"),
    )

    chain = prompt | llm | parser

    try:
        result = await chain.ainvoke(
            {
                "user_message": state["messages"][-1]["content"],
                "accumulated_knowledge": accumulated_knowledge or "（无）",
                "new_docs_content": new_docs_content or "（无新内容）",
                "format_instructions": parser.get_format_instructions(),
            }
        )
        
        return {
            "archived_docs": archived_docs,
            "archived_images": archived_images,
            "accumulated_knowledge": result.updated_knowledge,
        }
    except Exception as e:
        print(f"知识整合失败: {e}")
        # 尝试从 LLM 原始输出中提取内容
        try:
            # 重新调用 LLM 但不使用 parser
            raw_llm = ChatOpenAI(
                model=os.environ.get("GENERATION_MODEL", "gpt-4o-mini"),
                temperature=0.3,
                api_key=os.environ.get("OPENAI_API_KEY"),
                base_url=os.environ.get("OPENAI_API_BASE", "https://api.openai.com/v1"),
            )
            
            raw_prompt = f"""你是一个知识整合专家。请将新内容与已有知识整合，形成完整的知识概括。

之前累积的知识概括:
{accumulated_knowledge or "（无）"}

新检索到的内容:
{new_docs_content or "（无新内容）"}

请直接输出整合后的知识概括，不需要 JSON 格式，保持条理清晰即可。"""
            
            raw_response = await raw_llm.ainvoke(raw_prompt)
            updated_knowledge = raw_response.content.strip()
            
            print(f"  使用原始 LLM 输出作为备选")
            return {
                "archived_docs": archived_docs,
                "archived_images": archived_images,
                "accumulated_knowledge": updated_knowledge,
            }
        except Exception as fallback_e:
            print(f"原始 LLM 备选也失败: {fallback_e}")
            # 失败时仍然归档新内容，但保持旧知识
            return {
                "archived_docs": archived_docs,
                "archived_images": archived_images,
                "accumulated_knowledge": accumulated_knowledge,
            }


async def sufficiency_check_node(state: AgentState):
    """
    检查信息是否充足节点 - 仅判断当前知识是否足够回答问题

    Args:
        state: Agent 状态

    Returns:
        更新后的状态
    """
    from pydantic import BaseModel, Field
    from langchain_core.output_parsers import PydanticOutputParser
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_openai import ChatOpenAI
    import os

    user_message = state["messages"][-1]["content"]
    accumulated_knowledge = state.get("accumulated_knowledge", "")
    archived_docs = state.get("archived_docs", [])
    archived_images = state.get("archived_images", [])

    if not accumulated_knowledge:
        return {"is_sufficient": False, "modification_suggestion": "尚未检索到任何信息"}

    class SufficiencyCheck(BaseModel):
        is_sufficient: bool = Field(description="当前信息是否足够回答问题")
        modification_suggestion: str = Field(
            description="如果信息不足，生成下一步检索的修改建议；如果充足则为空字符串"
        )

    parser = PydanticOutputParser(pydantic_object=SufficiencyCheck)

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "你是一个信息充足性判断专家。"),
            (
                "user",
                """用户问题: {user_message}

当前累积的知识概括:
{accumulated_knowledge}

已归档文档数量: {doc_count} 篇
已归档图片数量: {img_count} 张

请判断当前知识是否足够回答用户问题。
- 如果知识充足，返回 is_sufficient=true，modification_suggestion 为空字符串
- 如果知识不足，返回 is_sufficient=false，并生成具体的修改建议，指导下一步应该检索什么内容

{format_instructions}""",
            ),
        ]
    )

    llm = ChatOpenAI(
        model=os.environ.get("GENERATION_MODEL", "gpt-4o-mini"),
        temperature=0.3,
        api_key=os.environ.get("OPENAI_API_KEY"),
        base_url=os.environ.get(
            "OPENAI_API_BASE", "https://api.openai.com/v1"),
    )

    chain = prompt | llm | parser

    try:
        result = await chain.ainvoke(
            {
                "user_message": user_message,
                "accumulated_knowledge": accumulated_knowledge,
                "doc_count": len(archived_docs),
                "img_count": len(archived_images),
                "format_instructions": parser.get_format_instructions(),
            }
        )
        return {
            "is_sufficient": result.is_sufficient,
            "modification_suggestion": result.modification_suggestion,
        }
    except Exception as e:
        print(f"充分性检查失败: {e}")
        return {"is_sufficient": False, "modification_suggestion": ""}


async def rag_response_node(state: AgentState):
    """
    基于归档知识回答节点 - 明确引用图片路径

    Args:
        state: Agent 状态

    Returns:
        更新后的状态
    """
    user_message = state["messages"][-1]["content"]
    accumulated_knowledge = state.get("accumulated_knowledge", "")
    archived_docs = state.get("archived_docs", [])
    archived_images = state.get("archived_images", [])

    # 构建文档详细内容
    docs_text = ""
    if archived_docs:
        docs_text = "【相关文档详细内容】\n" + "\n".join([
            f"文档{idx+1} (ID: {r.chunk_id}):\n{r.content or ''}"
            for idx, r in enumerate(archived_docs)
        ])

    # 构建图片详细信息
    images_text = ""
    if archived_images:
        images_text = "【相关图片信息】\n" + "\n".join([
            f"图片{idx+1}: 路径={r.img_path}, ID={r.img_anchor_id}\n"
            f"概述: {r.summary or '无'}\n"
            f"详细描述: {r.detail_desc or '无'}"
            for idx, r in enumerate(archived_images)
        ])

    prompt = f"""
    你是一位专业的知识问答助手。请基于以下信息回答用户问题。

    【累积的知识概括】
    {accumulated_knowledge}

    {docs_text}

    {images_text}

    用户问题：{user_message}

    回答要求：
    1. 基于以上信息回答，确保准确性
    2. 如果引用文档内容，请在句末注明出处，例如：（来源：文档1）
    3. 如果回答涉及图片，必须明确给出图片引用，格式为：![图片描述](图片路径)
       例如：白炭黑的微观形貌如图所示：![白炭黑SEM图](images/xxx.jpg)
    4. 如果信息不足以完全回答问题，请明确说明哪些部分不确定
    5. 回答要条理清晰，结构完整
    """

    messages = state["messages"][:-1] + [{"role": "user", "content": prompt}]

    response_text = ""
    async for token in stream_llm_response(messages):
        response_text += token

    return {"current_response": response_text}


async def direct_llm_node(state: AgentState):
    """
    直接LLM回答回答节点

    Args:
        state: Agent 状态

    Returns:
        更新后的状态
    """
    messages = state["messages"]

    response_text = ""
    async for token in stream_llm_response(messages):
        response_text += token

    return {"current_response": response_text}


async def relevance_fallback_node(state: AgentState):
    """
    相关性不足的 Fallback 节点 - 基于已检索到的内容回答

    Args:
        state: Agent 状态

    Returns:
        更新后的状态
    """
    user_message = state["messages"][-1]["content"]
    archived_docs = state.get("archived_docs", [])
    archived_images = state.get("archived_images", [])

    if not archived_docs and not archived_images:
        prompt = f"""
        用户问题: {user_message}

        请基于你的已有知识回答用户问题。如果无法确定，请明确说明。
        """
    else:
        results_content = ""
        if archived_docs:
            results_content = "【已检索文档】\n" + "\n".join(
                [f"文档: {r.content or ''}" for r in archived_docs]
            )
        if archived_images:
            results_content += "\n【已检索图片】\n" + "\n".join(
                [f"图片 (路径: {r.img_path}): {r.summary or ''}" for r in archived_images]
            )
        
        prompt = f"""
        用户问题: {user_message}

        已检索到的信息（可能不完全相关，但请尽力参考）:
        {results_content}

        请基于以上信息和你的已有知识回答用户问题。如果信息不足，请明确说明。
        """

    messages = state["messages"][:-1] + [{"role": "user", "content": prompt}]

    response_text = ""
    async for token in stream_llm_response(messages):
        response_text += token

    return {"current_response": response_text}


async def sufficiency_fallback_node(state: AgentState):
    """
    可回答性不足的 Fallback 节点 - 基于已累积的信息回答

    Args:
        state: Agent 状态

    Returns:
        更新后的状态
    """
    user_message = state["messages"][-1]["content"]
    accumulated_knowledge = state.get("accumulated_knowledge", "")
    archived_docs = state.get("archived_docs", [])
    archived_images = state.get("archived_images", [])

    if not accumulated_knowledge and not archived_docs and not archived_images:
        prompt = f"""
        用户问题: {user_message}

        请基于你的已有知识回答用户问题。如果无法确定，请明确说明。
        """
    else:
        docs_text = ""
        if archived_docs:
            docs_text = "【详细文档】\n" + "\n".join(
                [f"文档: {r.content or ''}" for r in archived_docs]
            )
        
        images_text = ""
        if archived_images:
            images_text = "【相关图片】\n" + "\n".join(
                [f"图片 (路径: {r.img_path}): {r.summary or ''}" for r in archived_images]
            )
        
        prompt = f"""
        用户问题: {user_message}

        已累积的知识概括:
        {accumulated_knowledge}

        {docs_text}

        {images_text}

        请基于以上信息和你的已有知识回答用户问题。如果信息不足，请明确说明。
        """

    messages = state["messages"][:-1] + [{"role": "user", "content": prompt}]

    response_text = ""
    async for token in stream_llm_response(messages):
        response_text += token

    return {"current_response": response_text}


def create_chat_graph():
    """
    创建 Agentic RAG Chat Graph

    流程：
    1. Start → Route (判断是否需要检索)
    2. Route → DirectLLM (直接回答)
    3. Route → QueryGen (生成查询) → RagRetrieval (检索) → RelevanceCheck (相关性检查，原地过滤)
        → UpdateKnowledge (更新知识) → SufficiencyCheck (充足性检查) → RagResponse (基于检索回答)
    4. 循环: RelevanceCheck → QueryGen (没有相关文档时), SufficiencyCheck → QueryGen (信息不足时)
    5. Fallback: 超过5次迭代后，相关性不足 → relevance_fallback，可回答性不足 → sufficiency_fallback

    Returns:
        编译后的 Graph
    """
    workflow = StateGraph(AgentState)

    workflow.add_node("route", route_node)
    workflow.add_node("query_gen", query_generation_node)
    workflow.add_node("rag_retrieval", rag_retrieval_node)
    workflow.add_node("relevance_check", relevance_check_node)
    workflow.add_node("update_knowledge", update_knowledge_node)
    workflow.add_node("sufficiency_check", sufficiency_check_node)
    workflow.add_node("rag_response", rag_response_node)
    workflow.add_node("direct_llm", direct_llm_node)
    workflow.add_node("relevance_fallback", relevance_fallback_node)
    workflow.add_node("sufficiency_fallback", sufficiency_fallback_node)

    workflow.set_entry_point("route")

    workflow.add_conditional_edges(
        "route",
        lambda state: "rag_retrieval"
        if state.get("needs_retrieval", False)
        else "direct_llm",
        {"rag_retrieval": "query_gen", "direct_llm": "direct_llm"},
    )

    workflow.add_edge("query_gen", "rag_retrieval")
    workflow.add_edge("rag_retrieval", "relevance_check")

    def route_relevance_check(state: AgentState) -> str:
        merged_results = state.get("merged_results", [])
        image_merged_results = state.get("image_merged_results", [])
        
        # 如果至少有一个非空列表，继续
        if merged_results or image_merged_results:
            return "update_knowledge"
        elif _should_continue_retrieval(state) == "continue":
            return "query_gen"
        else:
            return "relevance_fallback"

    workflow.add_conditional_edges(
        "relevance_check",
        route_relevance_check,
        {
            "update_knowledge": "update_knowledge",
            "query_gen": "query_gen",
            "relevance_fallback": "relevance_fallback",
        },
    )

    workflow.add_edge("update_knowledge", "sufficiency_check")

    def route_sufficiency_check(state: AgentState) -> str:
        if state.get("is_sufficient", False):
            return "rag_response"
        elif _should_continue_retrieval(state) == "continue":
            return "query_gen"
        else:
            return "sufficiency_fallback"

    workflow.add_conditional_edges(
        "sufficiency_check",
        route_sufficiency_check,
        {
            "rag_response": "rag_response",
            "query_gen": "query_gen",
            "sufficiency_fallback": "sufficiency_fallback",
        },
    )

    workflow.add_edge("rag_response", END)
    workflow.add_edge("direct_llm", END)
    workflow.add_edge("relevance_fallback", END)
    workflow.add_edge("sufficiency_fallback", END)

    return workflow.compile()


async def build_context_from_session(session_id: str, db_session) -> List[dict]:
    """
    从数据库会话中构建上下文消息历史

    Args:
        session_id: 会话 ID
        db_session: 数据库会话

    Returns:
        消息列表 [{"role": "user", "content": "..."}, ...]
    """
    from sqlalchemy import select

    # 导入模型
    try:
        from src.models.message import Message
    except ImportError:
        from models.message import Message

    # 查询该会话的历史消息
    query = (
        select(Message)
        .where(Message.session_id == session_id)
        .where(Message.is_deleted == False)
        .order_by(Message.created_at)
        .limit(20)  # 最多取最近 20 条
    )

    result = await db_session.execute(query)
    messages = result.scalars().all()

    # 转换为 LLM 消息格式
    context_messages = []
    for msg in messages:
        context_messages.append(
            {
                "role": msg.role,
                "content": msg.content,
            }
        )

    return context_messages
