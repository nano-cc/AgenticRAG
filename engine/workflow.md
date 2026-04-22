# Agentic RAG 工作流程图

## 主循环流程图

```mermaid
graph TB
    Start([开始]) --> Route[路由节点<br/>Route<br/>判断是否需要检索]
    Route -->|直接回答| DirectLLM[LLM直接回答<br/>DirectLLM]
    Route -->|需要检索| QueryGen[生成检索查询<br/>Query Generation<br/>携带重试信息]
    
    QueryGen -->|重试次数<3| RagRAG[RAG子图检索<br/>RAG Retrieval<br/>向量+关键词检索]
    RagRAG --> Relevance{检索结果相关?<br/>Relevance Check}
    Relevance -->|否| QueryGen
    Relevance -->|是| Context[保存到上下文<br/>Add to Context]
    
    Context --> Sufficiency{信息足够回答?<br/>Sufficiency Check}
    Sufficiency -->|否| QueryGen
    Sufficiency -->|是| RagLLM[基于检索内容生成回答<br/>RAG Response]
    
    DirectLLM --> End([结束])
    RagLLM --> End
    
    style Route fill:#3498db
    style QueryGen fill:#f39c12
    style RagRAG fill:#e74c3c
    style Relevance fill:#95a5a6
    style Context fill:#27ae60
    style Sufficiency fill:#95a5a6
    style RagLLM fill:#16a085
```

## RAG子图流程图

```mermaid
graph TB
    RagStart([RAG检索开始]) --> VectorSearch[PostgreSQL向量检索<br/>Vector Search]
    VectorSearch --> KeywordSearch[Elasticsearch关键词检索<br/>Keyword Search]
    KeywordSearch --> MergeResults[合并检索结果<br/>Merge Results<br/>去重+排序]
    MergeResults --> RagEnd([RAG检索结束])
    
    style VectorSearch fill:#8e44ad
    style KeywordSearch fill:#2980b9
    style MergeResults fill:#d35400
```

## 状态流转图详细设计

```mermaid
stateDiagram-v2
    [*] --> Start
    Start --> Route: 用户输入
    Route --> DirectAnswer: 不需要检索
    Route --> AgenticRAG: 需要检索
    DirectAnswer --> [*]: 直接返回
    
    AgenticRAG --> QueryGen
    QueryGen --> RAGSearch: 重试<3次
    RAGSearch --> CheckRelevance
    CheckRelevance --> QueryGen: 不相关(携带上次结果)
    CheckRelevance --> AddContext: 相关
    AddContext --> CheckSufficiency
    CheckSufficiency --> QueryGen: 信息不足
    CheckSufficiency --> RAGResponse: 信息充足
    RAGResponse --> [*]: 返回答案
    
    QueryGen --> [*]: 重试>=3次
```

## 详细节点说明

### 1. Route（路由节点）
**功能**: 判断用户问题是否需要检索外部资料

**输入**: 用户问题
**输出**: needs_retrieval (bool)

**逻辑**:
- 分析用户问题的类型
- 涉及具体事实、数据、文档内容 → 需要检索
- 闲聊、问候、简单对话 → 直接回答

### 2. Query Generation（查询生成节点）
**功能**: 生成用于检索的查询语句

**输入**: 用户问题、重试次数、历史检索结果
**输出**: query (str)、retry_count (int)

**逻辑**:
- 首次: 基于用户问题生成检索查询
- 重试: 携带上次查询和检索结果概述，要求LLM调整策略

**循环条件**: retry_count < max_retries (默认3次)

### 3. RAG Retrieval（检索节点）
**功能**: 执行混合检索

**输入**: query (str)
**输出**: retrieval_results (List[dict])

**子流程**:
1. **Vector Search**: PostgreSQL向量检索 (语义相似)
2. **Keyword Search**: Elasticsearch关键词检索 (精确匹配)
3. **Merge Results**: 合并、去重、排序

### 4. Relevance Check（相关性检查节点）
**功能**: 判断检索结果是否与用户问题相关

**输入**: 用户问题、检索结果
**输出**: is_relevant (bool)

**逻辑**:
- 将检索结果摘要提供给LLM
- LLM判断相关性
- 相关 → Add Context
- 不相关 → 回到Query Generation (携带反馈)

### 5. Add to Context（上下文保存节点）
**功能**: 将相关检索结果保存到上下文

**输入**: retrieval_results
**输出**: context (List[str])

**逻辑**:
- 提取检索结果的content
- 扩展到context列表
- 传递给Sufficiency Check

### 6. Sufficiency Check（充足性检查节点）
**功能**: 判断已有信息是否足够回答用户问题

**输入**: 用户问题、context
**输出**: is_sufficient (bool)

**逻辑**:
- 将当前context提供给LLM
- LLM判断是否充足
- 充足 → RAG Response
- 不充足 → 回到Query Generation (需要更多检索)

**循环条件**: retry_count < max_retries

### 7. RAG Response（RAG回答节点）
**功能**: 基于检索内容生成最终回答

**输入**: 用户问题、context、消息历史
**输出**: current_response (str)

**逻辑**:
- 构造包含context的prompt
- 调用LLM生成答案
- 如果context中没有相关信息，明确说明

### 8. Direct LLM（直接回答节点）
**功能**: 对于不需要检索的问题，直接调用LLM

**输入**: 消息历史
**输出**: current_response (str)

**逻辑**:
- 直接使用用户消息历史
- 调用LLM生成答案

## 循环控制机制

### 查询重试循环
- **触发条件**: 检索结果不相关 或 信息不充足
- **退出条件**: retry_count >= max_retries (默认3次)
- **反馈机制**: 携带上次查询和检索结果概述，引导LLM优化查询

### 上下文累积
- 每次相关检索结果都添加到context
- 多次检索可以累积更多信息
- 最终回答基于所有累积的context

## 状态定义

```python
class AgentState(TypedDict):
    messages: List[dict]              # 消息历史
    current_response: str              # 当前响应内容
    session_id: Optional[str]          # 会话ID
    
    needs_retrieval: bool              # 是否需要检索
    query: str                         # 当前检索查询
    retrieval_results: List[dict]      # 检索结果
    context: List[str]                 # 上下文内容
    retry_count: int                   # 重试次数
    max_retries: int                   # 最大重试次数
    is_relevant: bool                  # 检索结果是否相关
    is_sufficient: bool                # 信息是否充足
```

## 文件结构

```
engine/
├── __init__.py
├── graph.py          # 主图逻辑
├(state.py           # 状态定义
└── llm.py            # LLM调用

backend/src/
├── models/
│   ├── doc_chunk.py  # 文档分块表(向量检索)
│   └── document.py   # 文档表
└── services/
    ├── vector_search.py    # 向量检索服务
    └── keyword_search.py   # 关键词检索服务
```

## 实现要点

1. **LangGraph框架**: 使用StateGraph构建有向状态的图
2. **异步节点**: 所有节点都是async函数
3. **条件边**: 使用add_conditional_edges实现循环
4. **状态更新**: 每个节点返回状态更新字典
5. **检索服务**: _vector_search和_keyword_search待实现实际数据库连接
