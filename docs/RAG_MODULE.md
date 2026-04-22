# RAG 检索模块

## 概述

`engine/rag.py` 提供纯粹的文档检索功能，不涉及任何流程控制逻辑。

**职责边界**:
- `engine/rag.py`: 纯粹的检索逻辑（向量搜索 + 关键词搜索）
- `engine/graph.py`: 完整的流程控制（QueryGen → RAG → Relevance → AddContext → Sufficiency）

## 架构设计

### RAG Graph 内部流程

```
vector_search (向量检索)
    ↓
keyword_search (关键词检索)
    ↓
merge_results (结果合并)
```

### 主 Graph 的完整流程

```
route (判断是否需要检索)
    ↓ (需要检索)         (不需要)
    ↓                    ↓
query_gen → rag_retrieval → relevance_check → add_context → sufficiency_check → rag_response
    ↑                                ↑                              ↑
    └──────── (不相关) ─────────────┘         (信息不足)          └── direct_llm
```

## RAG 模块 (`engine/rag.py`)

### 核心组件

1. **RAGState**: 检索状态
   - `query`: 查询内容
   - `vector_results`: 向量检索结果
   - `keyword_results`: 关键词检索结果
   - `merged_results`: 合并后的结果

2. **节点函数**:
   - `vector_search_node`: PostgreSQL 向量检索
   - `keyword_search_node`: Elasticsearch 关键词检索
   - `merge_results_node`: 混合检索结果合并

3. **对外接口**:
   - `retrieve_documents(query: str)`: 输入查询，返回相关文档

## 使用方式

### 1. 直接调用检索接口

```python
import asyncio
from engine.rag import retrieve_documents

async def main():
    results = await retrieve_documents("农药对蜜蜂的影响")

    for r in results:
        print(f"Score: {r['score']}")
        print(f"Content: {r['content']}")

asyncio.run(main())
```

### 2. 在主 Graph 中调用

`engine/graph.py` 中的 `rag_retrieval_node`:

```python
async def rag_retrieval_node(state: AgentState):
    from .rag import retrieve_documents

    query = state.get("query", "")
    retrieval_results = await retrieve_documents(query)

    return {"retrieval_results": retrieval_results}
```

## 设计原则

1. **单一职责**: RAG模块只负责检索，不负责流程控制
2. **清晰边界**: 检索逻辑与流程控制完全分离
3. **易于扩展**: 未来可添加新的检索策略（如混合检索、重排序）
4. **独立测试**: RAG模块可独立测试

## 扩展方向

未来可在 `rag.py` 中添加：

- 重排序节点
- 结果过滤节点
- 多模态检索节点
- 自适应检索策略节点

## 文件结构

```
engine/
├── rag.py          # 纯粹的检索模块
├── graph.py        # 主流程控制
├── llm.py          # LLM 服务
└── state.py        # 状态定义

examples/
└── rag_usage_example.py  # 使用示例
```
