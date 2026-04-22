"""
Agent State 定义
"""

from typing import TypedDict, List, Optional


class AgentState(TypedDict):
    """Agent 状态"""

    messages: List[dict]  # 消息历史 [{"role": "user", "content": "..."}]
    current_response: str  # 当前响应内容
    session_id: Optional[str]  # 会话 ID

    needs_retrieval: bool  # 是否需要检索
    query: str  # 当前检索查询
    retrieval_results: List[dict]  # 检索结果（包含id属性）
    relevant_doc_ids: List[str]  # 相关文档ID列表
    context: List[dict]  # 上下文内容（包含文档信息和内容）
    retry_count: int  # 重试次数
    max_retries: int  # 最大重试次数
    query_history: List[str]  # 查询历史
    accumulated_info: str  # 累积信息概括
    modification_suggestion: str  # 修改建议
    is_sufficient: bool  # 信息是否充足
