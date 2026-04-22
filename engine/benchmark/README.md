# 图片 RAG 召回率基准测试

## 测试说明

本测试用于评估 `doc_images_context` 和 `doc_images_direct` 两张图片表的向量检索召回率。

## 主要特性

### Embedding 缓存

测试脚本会自动缓存所有问题的 embedding 向量到 `question_embeddings_cache.json` 文件中。

- **第一次运行**：调用 API 获取所有问题的 embedding，并保存到缓存文件
- **后续运行**：直接从缓存文件加载，无需调用 API，大幅加快测试速度

缓存文件格式：
```json
{
  "问题文本 1": [0.01, 0.02, ...],
  "问题文本 2": [0.03, 0.04, ...]
}
```

## 测试数据

- 测试数据文件：`image_recall.json`
- 包含 150 个问题
- 每个问题包含：
  - `question`: 查询问题文本
  - `ground_truth_img_id`: 应该召回的正确图片 ID

## 测试指标

### Recall@k
召回率，表示在 top-k 结果中找到正确答案的比例。

```
Recall@k = (检索到的相关文档数) / (总相关文档数)
```

由于每个问题只有一个正确答案，所以：
- Recall@k = 1.0 表示正确答案在 top-k 中
- Recall@k = 0.0 表示正确答案不在 top-k 中

### nDCG@k (Normalized Discounted Cumulative Gain)
归一化折损累积增益，考虑了正确答案的排名位置。

```
DCG@k = sum(rel_i / log2(i+1)) for i=1 to k
nDCG@k = DCG@k / IDCG@k
```

- nDCG@k = 1.0 表示正确答案排在第 1 位
- nDCG@k 越低表示正确答案排名越靠后

## 运行测试

### 方式 1：交互式运行

```bash
cd /mnt/Data/projs/AgentProjs/bedtimenews-agent/engine
../.venv/bin/python benchmark/image_rag_benchmark.py
```

然后根据提示选择测试模式：

**测试模式：**
1. **测试 summary_vec（对比 context 表 vs direct 表）**
   - 同时测试两张表的 summary_vec 向量
   - 对比相同向量类型下，不同表结构的检索效果

2. **测试 detail_vec（对比 context 表 vs direct 表）**
   - 同时测试两张表的 detail_vec 向量
   - 对比相同向量类型下，不同表结构的检索效果

3. **测试所有向量类型（完整对比）**
   - 依次测试 4 种组合：
     1. context 表 + summary_vec
     2. direct 表 + summary_vec
     3. context 表 + detail_vec
     4. direct 表 + detail_vec

### 测试结果输出格式

测试结果按向量类型分组显示对比：

```
================================================================================
【summary_vec 对比】
================================================================================

K 值        context_recall context_ndcg   direct_recall  direct_ndcg   
----------------------------------------------------------------------
5          0.8500         0.7200         0.8200         0.7000        
10         0.9000         0.7800         0.8800         0.7600        
15         0.9333         0.8100         0.9133         0.7900        

详细统计:
  doc_images_context (context):
    K=5: Recall=0.8500, nDCG=0.7200
    K=10: Recall=0.9000, nDCG=0.7800
    K=15: Recall=0.9333, nDCG=0.8100

  doc_images_direct (direct):
    K=5: Recall=0.8200, nDCG=0.7000
    K=10: Recall=0.8800, nDCG=0.7600
    K=15: Recall=0.9133, nDCG=0.7900
```

### 方式 2：修改脚本直接运行

修改脚本末尾的 `main()` 函数，直接调用特定测试：

```python
# 直接测试 doc_images_context 表的 summary_vec
results = run_benchmark_for_table(
    "doc_images_context",
    search_context_table,
    benchmark_data,
    embedding_service,
    pg_client,
    vec_type="summary"
)
```

## 测试结果

测试结果保存在 `benchmark/image_rag_results.json`

### 结果格式

```json
{
  "summary": {
    "doc_images_context": {
      "summary": {
        "recall@5": {
          "mean": 0.85,
          "std": 0.36,
          "min": 0.0,
          "max": 1.0
        },
        "ndcg@5": {
          "mean": 0.72,
          "std": 0.31,
          "min": 0.0,
          "max": 1.0
        }
      }
    }
  },
  "detailed_results": {
    ...
  }
}
```

## 测试配置

测试的 k 值：5, 10, 15

可在脚本中修改：
```python
K_VALUES = [5, 10, 15]
```

## 依赖

- Python 3.8+
- psycopg2
- elasticsearch
- 豆包 embedding API 访问权限

## 运行时间

- 单个表测试：约 5-10 分钟（150 个问题）
- 完整测试（4 个表/向量组合）：约 20-40 分钟

## 性能优化建议

如果测试时间过长，可以考虑：
1. 减少测试问题数量（修改 `benchmark_data["questions"]`）
2. 减小 `K_VALUES` 中的最大值
3. 增加 embedding API 的 batch size
