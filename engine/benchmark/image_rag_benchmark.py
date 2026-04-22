"""
图片 RAG 召回率基准测试脚本

测试 doc_images_context 和 doc_images_direct 两张表的召回率
测试指标包括 Recall@k 和 nDCG@k (k=5,10,15)
"""

import sys
import os
import json
from typing import List, Dict, Tuple
import math

# 添加项目根目录到 sys.path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from embedding.embedding_service import EmbeddingService
from utils import PostgresClient, ImageSearchResult
from utils.config import POSTGRES_CONFIGS


# 数据库配置
DB_CONFIG = POSTGRES_CONFIGS["test"]

# 测试的 k 值
K_VALUES = [5, 10, 15]

# 测试数据文件路径
BENCHMARK_DATA_PATH = os.path.join(
    project_root, "benchmark", "image_recall.json"
)

# Embedding 缓存文件路径
EMBEDDING_CACHE_PATH = os.path.join(
    project_root, "benchmark", "question_embeddings_cache.json"
)


def load_benchmark_data() -> Dict:
    """加载基准测试数据"""
    with open(BENCHMARK_DATA_PATH, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_question_embeddings_cache() -> Dict[str, List[float]]:
    """
    加载问题 embedding 缓存
    
    Returns:
        字典：{question_text: embedding_vector}
    """
    if os.path.exists(EMBEDDING_CACHE_PATH):
        with open(EMBEDDING_CACHE_PATH, 'r', encoding='utf-8') as f:
            cache = json.load(f)
        print(f"✓ 从缓存加载了 {len(cache)} 个问题的 embedding")
        return cache
    return {}


def save_question_embeddings_cache(cache: Dict[str, List[float]]):
    """
    保存问题 embedding 缓存到文件
    
    Args:
        cache: 字典 {question_text: embedding_vector}
    """
    with open(EMBEDDING_CACHE_PATH, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)
    print(f"✓ 已保存 {len(cache)} 个问题的 embedding 到缓存文件")


def get_questions_embedding(
    questions: List[str],
    embedding_service: EmbeddingService
) -> List[List[float]]:
    """
    获取问题的 embedding 向量（带缓存）
    
    Args:
        questions: 问题文本列表
        embedding_service: Embedding 服务
    
    Returns:
        embedding 向量列表
    """
    # 加载缓存
    cache = load_question_embeddings_cache()
    
    # 分离已有缓存和需要新获取的问题
    cached_embeddings = []
    questions_to_fetch = []
    fetch_indices = []  # 需要获取的问题在原列表中的索引
    
    for i, q in enumerate(questions):
        if q in cache:
            cached_embeddings.append((i, cache[q]))
        else:
            questions_to_fetch.append(q)
            fetch_indices.append(i)
    
    # 如果需要获取新问题，调用 API
    new_embeddings = []
    if questions_to_fetch:
        print(f"  需要获取 {len(questions_to_fetch)} 个新问题的 embedding...")
        new_embeddings = embedding_service.embed_texts(questions_to_fetch)

        # 更新缓存
        for i, q in enumerate(questions_to_fetch):
            cache[q] = new_embeddings[i]

        # 保存缓存
        save_question_embeddings_cache(cache)
    else:
        print("  所有问题的 embedding 都已缓存，无需调用 API")

    # 构建最终结果（按原顺序）
    result = [None] * len(questions)

    # 填充缓存的 embedding
    for i, emb in cached_embeddings:
        result[i] = emb

    # 填充新获取的 embedding
    for idx, i in enumerate(fetch_indices):
        result[i] = new_embeddings[idx]

    return result


def search_context_table(
    pg_client: PostgresClient,
    query_embedding: List[float],
    top_k: int,
    vec_type: str = "summary"
) -> List[str]:
    """
    在 doc_images_context 表中检索
    
    Returns:
        返回检索到的图片 ID 列表（按相似度排序）
    """
    results = pg_client.search_images_context(
        query_embedding,
        top_k=top_k,
        vec_type=vec_type
    )
    return [r.img_anchor_id for r in results]


def search_direct_table(
    pg_client: PostgresClient,
    query_embedding: List[float],
    top_k: int,
    vec_type: str = "summary"
) -> List[str]:
    """
    在 doc_images_direct 表中检索
    
    Returns:
        返回检索到的图片 ID 列表（按相似度排序）
    """
    results = pg_client.search_images_direct(
        query_embedding,
        top_k=top_k,
        vec_type=vec_type
    )
    return [r.img_anchor_id for r in results]


def calculate_recall(retrieved: List[str], ground_truth: str, k: int) -> float:
    """
    计算 Recall@k
    
    Recall@k = (检索到的相关文档数) / (总相关文档数)
    这里每个问题只有一个相关文档 (ground_truth)
    """
    top_k_results = retrieved[:k]
    if ground_truth in top_k_results:
        return 1.0
    return 0.0


def calculate_dcg(retrieved: List[str], ground_truth: str, k: int) -> float:
    """
    计算 DCG@k (Discounted Cumulative Gain)
    
    DCG@k = sum(rel_i / log2(i+1)) for i=1 to k
    这里 rel_i = 1 如果第 i 个结果是相关文档，否则为 0
    """
    dcg = 0.0
    for i, img_id in enumerate(retrieved[:k], 1):
        if img_id == ground_truth:
            dcg += 1.0 / math.log2(i + 1)
    return dcg


def calculate_idcg(ground_truth: str, k: int) -> float:
    """
    计算 IDCG@k (Ideal DCG)
    
    理想情况下，相关文档排在第 1 位
    IDCG@k = 1 / log2(1+1) = 1.0 (如果 k >= 1)
    """
    if k >= 1:
        return 1.0 / math.log2(2)  # = 1.0
    return 0.0


def calculate_ndcg(retrieved: List[str], ground_truth: str, k: int) -> float:
    """
    计算 nDCG@k (Normalized DCG)

    nDCG@k = DCG@k / IDCG@k
    """
    dcg = calculate_dcg(retrieved, ground_truth, k)
    idcg = calculate_idcg(ground_truth, k)

    if idcg == 0:
        return 0.0
    return dcg / idcg


def calculate_rrf(rank_lists: List[List[str]], k: int = 60) -> List[str]:
    """
    计算 RRF (Reciprocal Rank Fusion) 融合排序

    RRF 公式：RRF(d) = Σ(1 / (k + rank_i(d)))
    其中 k 是常数（默认60），rank_i(d) 是文档 d 在第 i 个列表中的排名

    Args:
        rank_lists: 多个排序列表（每个列表是 img_anchor_id 列表）
        k: RRF 常数，默认 60

    Returns:
        融合后的排序列表（按 RRF 分数降序）
    """
    rrf_scores = {}

    for rank_list in rank_lists:
        for rank, img_id in enumerate(rank_list, 1):
            if img_id not in rrf_scores:
                rrf_scores[img_id] = 0.0
            rrf_scores[img_id] += 1.0 / (k + rank)

    # 按 RRF 分数降序排序
    sorted_results = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)
    return sorted_results


def run_benchmark_for_table(
    table_name: str,
    search_func,
    benchmark_data: Dict,
    embedding_service: EmbeddingService,
    pg_client: PostgresClient,
    vec_type: str = "summary"
) -> Dict:
    """
    对单个表运行基准测试
    
    Args:
        table_name: 表名
        search_func: 检索函数
        benchmark_data: 测试数据
        embedding_service: Embedding 服务
        pg_client: PostgreSQL 客户端
        vec_type: 向量类型 (summary/detail)
    
    Returns:
        测试结果字典
    """
    questions = benchmark_data["questions"]
    question_texts = [q["question"] for q in questions]
    
    # 批量获取所有问题的 embedding（带缓存）
    print(f"\n[1] 获取问题 embedding（使用缓存）...")
    all_embeddings = get_questions_embedding(question_texts, embedding_service)
    
    # 存储每个 k 值的指标
    results = {
        table_name: {
            vec_type: {
                k: {
                    "recall": [],
                    "ndcg": [],
                    "queries": []
                }
                for k in K_VALUES
            }
        }
    }
    
    print(f"\n[2] 开始检索测试...")
    print(f"{'='*80}")
    print(f"测试表：{table_name} (vec_type={vec_type})")
    print(f"{'='*80}")
    
    for i, (q_data, query_embedding) in enumerate(zip(questions, all_embeddings)):
        question = q_data["question"]
        ground_truth = q_data["ground_truth_img_id"]
        
        # 执行检索（获取足够的结果以计算所有 k 值）
        max_k = max(K_VALUES)
        retrieved = search_func(pg_client, query_embedding, max_k, vec_type)
        
        # 计算每个 k 值的指标
        for k in K_VALUES:
            recall = calculate_recall(retrieved, ground_truth, k)
            ndcg = calculate_ndcg(retrieved, ground_truth, k)
            
            results[table_name][vec_type][k]["recall"].append(recall)
            results[table_name][vec_type][k]["ndcg"].append(ndcg)
            results[table_name][vec_type][k]["queries"].append({
                "question": question[:50] + "...",
                "ground_truth": ground_truth,
                "recall": recall,
                "ndcg": ndcg,
                "retrieved_top_1": retrieved[0] if retrieved else None
            })
        
        # 显示进度
        if (i + 1) % 10 == 0:
            print(f"  进度：{i + 1}/{len(questions)}")
    
    return results


def print_summary_results(all_results: Dict):
    """打印汇总结果（按向量类型分组对比，包含 RRF 融合）"""
    print("\n" + "="*80)
    print("测试结果汇总")
    print("="*80)

    # 按向量类型分组
    vec_types = {}
    for table_name, table_results in all_results.items():
        for vec_type_key, vec_results in table_results.items():
            # 判断是 RRF 融合还是普通向量类型
            if vec_type_key == "rrf_fusion":
                actual_vec_type = "rrf_fusion"
            else:
                # 从表名推断向量类型
                if "context" in table_name.lower():
                    actual_vec_type = "summary_vec" if "summary" in vec_type_key.lower() else "detail_vec"
                else:
                    actual_vec_type = "summary_vec" if "summary" in vec_type_key.lower() else "detail_vec"

            if actual_vec_type not in vec_types:
                vec_types[actual_vec_type] = {}

            vec_types[actual_vec_type][table_name] = vec_results

    # 打印每个向量类型的对比结果
    for vec_type, tables in vec_types.items():
        print(f"\n{'='*80}")
        if vec_type == "rrf_fusion":
            print(f"【RRF Fusion 对比】(summary_vec + detail_vec 融合)")
        else:
            print(f"【{vec_type} 对比】")
        print(f"{'='*80}")

        # 打印表头
        print(f"\n{'K 值':<10}", end="")
        for table_name in tables.keys():
            short_name = "context" if "context" in table_name.lower() else "direct"
            print(f" {short_name}_recall".ljust(14), end="")
            print(f" {short_name}_ndcg".ljust(14), end="")
        print()
        print("-" * (10 + len(tables) * 28))

        # 打印每个 k 值的结果
        for k in K_VALUES:
            print(f"{k:<10}", end="")
            for table_name, vec_results in tables.items():
                recall_values = vec_results[k]["recall"]
                ndcg_values = vec_results[k]["ndcg"]

                avg_recall = sum(recall_values) / len(recall_values)
                avg_ndcg = sum(ndcg_values) / len(ndcg_values)

                short_name = "context" if "context" in table_name.lower() else "direct"
                print(f" {avg_recall:<14.4f}", end="")
                print(f" {avg_ndcg:<14.4f}", end="")
            print()

        # 打印详细统计
        print(f"\n详细统计:")
        for table_name, vec_results in tables.items():
            short_name = "context" if "context" in table_name.lower() else "direct"
            vec_label = "RRF Fusion" if vec_type == "rrf_fusion" else vec_type
            print(f"\n  {table_name} ({short_name}, {vec_label}):")

            for k in K_VALUES:
                recall_values = vec_results[k]["recall"]
                ndcg_values = vec_results[k]["ndcg"]

                avg_recall = sum(recall_values) / len(recall_values)
                avg_ndcg = sum(ndcg_values) / len(ndcg_values)

                print(f"    K={k}: Recall={avg_recall:.4f}, nDCG={avg_ndcg:.4f}")


def save_results(all_results: Dict, output_path: str):
    """保存结果到 JSON 文件"""
    # 计算汇总统计
    summary = {}

    # 按向量类型分组
    vec_types = {}
    for table_name, table_results in all_results.items():
        for vec_type_key, vec_results in table_results.items():
            # 判断是 RRF 融合还是普通向量类型
            if vec_type_key == "rrf_fusion":
                actual_vec_type = "rrf_fusion"
            else:
                # 从表名推断向量类型
                if "context" in table_name.lower():
                    actual_vec_type = "summary_vec" if "summary" in vec_type_key.lower() else "detail_vec"
                else:
                    actual_vec_type = "summary_vec" if "summary" in vec_type_key.lower() else "detail_vec"

            if actual_vec_type not in vec_types:
                vec_types[actual_vec_type] = {}

            vec_types[actual_vec_type][table_name] = vec_results

    # 保存每个向量类型的对比结果
    for vec_type, tables in vec_types.items():
        summary[vec_type] = {}

        for table_name, vec_results in tables.items():
            short_name = "context" if "context" in table_name.lower() else "direct"
            summary[vec_type][short_name] = {}

            for k in K_VALUES:
                recall_values = vec_results[k]["recall"]
                ndcg_values = vec_results[k]["ndcg"]

                summary[vec_type][short_name][f"recall@{k}"] = {
                    "mean": sum(recall_values) / len(recall_values),
                    "std": (sum((x - sum(recall_values)/len(recall_values))**2 for x in recall_values) / len(recall_values)) ** 0.5,
                    "min": min(recall_values),
                    "max": max(recall_values)
                }

                summary[vec_type][short_name][f"ndcg@{k}"] = {
                    "mean": sum(ndcg_values) / len(ndcg_values),
                    "std": (sum((x - sum(ndcg_values)/len(ndcg_values))**2 for x in ndcg_values) / len(ndcg_values)) ** 0.5,
                    "min": min(ndcg_values),
                    "max": max(ndcg_values)
                }

    # 保存完整结果
    output_data = {
        "summary": summary,
        "detailed_results": all_results
    }

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    print(f"\n结果已保存到：{output_path}")


def run_benchmark_rrf_fusion(
    table_name: str,
    search_func,
    benchmark_data: Dict,
    all_embeddings: List[List[float]],
    pg_client: PostgresClient,
    rrf_k: int = 60
) -> Dict:
    """
    对单个表运行 RRF 融合基准测试（summary_vec + detail_vec 融合）

    Args:
        table_name: 表名
        search_func: 检索函数 (pg_client, query_embedding, top_k, vec_type) -> List[str]
        benchmark_data: 测试数据
        all_embeddings: 预获取的问题 embedding 列表
        pg_client: PostgreSQL 客户端
        rrf_k: RRF 常数，默认 60

    Returns:
        测试结果字典
    """
    questions = benchmark_data["questions"]

    # 存储每个 k 值的指标
    results = {
        table_name: {
            "rrf_fusion": {
                k: {
                    "recall": [],
                    "ndcg": [],
                    "queries": []
                }
                for k in K_VALUES
            }
        }
    }

    print(f"\n[RRF Fusion] 开始检索测试...")
    print(f"{'='*80}")
    print(f"测试表：{table_name} (RRF Fusion: summary_vec + detail_vec, rrf_k={rrf_k})")
    print(f"{'='*80}")

    for i, (q_data, query_embedding) in enumerate(zip(questions, all_embeddings)):
        question = q_data["question"]
        ground_truth = q_data["ground_truth_img_id"]

        # 分别获取 summary_vec 和 detail_vec 的检索结果
        max_k = max(K_VALUES)
        retrieved_summary = search_func(pg_client, query_embedding, max_k, "summary")
        retrieved_detail = search_func(pg_client, query_embedding, max_k, "detail")

        # 使用 RRF 融合两个检索结果
        retrieved_fused = calculate_rrf([retrieved_summary, retrieved_detail], k=rrf_k)

        # 计算每个 k 值的指标
        for k in K_VALUES:
            recall = calculate_recall(retrieved_fused, ground_truth, k)
            ndcg = calculate_ndcg(retrieved_fused, ground_truth, k)

            results[table_name]["rrf_fusion"][k]["recall"].append(recall)
            results[table_name]["rrf_fusion"][k]["ndcg"].append(ndcg)
            results[table_name]["rrf_fusion"][k]["queries"].append({
                "question": question[:50] + "...",
                "ground_truth": ground_truth,
                "recall": recall,
                "ndcg": ndcg,
                "retrieved_top_1": retrieved_fused[0] if retrieved_fused else None
            })

        # 显示进度
        if (i + 1) % 10 == 0:
            print(f"  进度：{i + 1}/{len(questions)}")

    return results


def run_benchmark_for_table_with_embeddings(
    table_name: str,
    search_func,
    benchmark_data: Dict,
    all_embeddings: List[List[float]],
    pg_client: PostgresClient
) -> Dict:
    """
    对单个表运行基准测试（使用预获取的 embedding）
    
    Args:
        table_name: 表名
        search_func: 检索函数 (pg_client, query_embedding, top_k) -> List[str]
        benchmark_data: 测试数据
        all_embeddings: 预获取的问题 embedding 列表
        pg_client: PostgreSQL 客户端
    
    Returns:
        测试结果字典
    """
    questions = benchmark_data["questions"]
    
    # 存储每个 k 值的指标
    results = {
        table_name: {
            "default": {
                k: {
                    "recall": [],
                    "ndcg": [],
                    "queries": []
                }
                for k in K_VALUES
            }
        }
    }
    
    print(f"\n[2] 开始检索测试...")
    print(f"{'='*80}")
    print(f"测试表：{table_name}")
    print(f"{'='*80}")
    
    for i, (q_data, query_embedding) in enumerate(zip(questions, all_embeddings)):
        question = q_data["question"]
        ground_truth = q_data["ground_truth_img_id"]
        
        # 执行检索（获取足够的结果以计算所有 k 值）
        max_k = max(K_VALUES)
        retrieved = search_func(pg_client, query_embedding, max_k)
        
        # 计算每个 k 值的指标
        for k in K_VALUES:
            recall = calculate_recall(retrieved, ground_truth, k)
            ndcg = calculate_ndcg(retrieved, ground_truth, k)
            
            results[table_name]["default"][k]["recall"].append(recall)
            results[table_name]["default"][k]["ndcg"].append(ndcg)
            results[table_name]["default"][k]["queries"].append({
                "question": question[:50] + "...",
                "ground_truth": ground_truth,
                "recall": recall,
                "ndcg": ndcg,
                "retrieved_top_1": retrieved[0] if retrieved else None
            })
        
        # 显示进度
        if (i + 1) % 10 == 0:
            print(f"  进度：{i + 1}/{len(questions)}")
    
    return results


def main():
    """主函数"""
    print("="*80)
    print("图片 RAG 召回率基准测试")
    print("="*80)
    
    # 加载测试数据
    print("\n[1] 加载测试数据...")
    benchmark_data = load_benchmark_data()
    print(f"✓ 加载完成，共 {len(benchmark_data['questions'])} 个问题")
    
    # 初始化服务
    print("\n[2] 初始化服务...")
    embedding_service = EmbeddingService()
    print(f"  - Embedding 模型：{embedding_service.embedding_model}")
    
    pg_client = PostgresClient(DB_CONFIG)
    if not pg_client.connect():
        print("✗ PostgreSQL 连接失败")
        return
    print("  ✓ PostgreSQL 连接成功")
    
    # 预获取所有问题的 embedding（一次获取，多次复用）
    print("\n[3] 预获取所有问题的 embedding...")
    question_texts = [q["question"] for q in benchmark_data["questions"]]
    all_embeddings = get_questions_embedding(question_texts, embedding_service)
    print(f"✓ 共获取 {len(all_embeddings)} 个 embedding 向量")
    
    # 选择测试模式
    print("\n[4] 选择测试模式:")
    print("  1. 测试 summary_vec (对比 context 表 vs direct 表)")
    print("  2. 测试 detail_vec (对比 context 表 vs direct 表)")
    print("  3. 测试所有向量类型（完整对比）")
    print("  4. 测试 RRF 融合 (summary_vec + detail_vec 融合排序)")
    print("  5. 测试所有模式（包括 RRF 融合的完整对比）")

    choice = input("\n请输入选项 (1/2/3/4/5): ").strip()
    
    all_results = {}
    
    # 创建检索函数包装器
    def create_search_wrapper(search_func, vec_type):
        def wrapper(pg_client, query_embedding, top_k):
            return search_func(pg_client, query_embedding, top_k, vec_type)
        return wrapper
    
    if choice == "1":
        # 测试 summary_vec - 对比两张表
        print("\n" + "="*80)
        print("测试 summary_vec (对比 context 表 vs direct 表)")
        print("="*80)
        
        print("\n[4.1] 测试 doc_images_context 表 (summary_vec)...")
        results_context = run_benchmark_for_table_with_embeddings(
            "doc_images_context",
            create_search_wrapper(search_context_table, "summary"),
            benchmark_data,
            all_embeddings,
            pg_client
        )
        all_results.update(results_context)
        
        print("\n[4.2] 测试 doc_images_direct 表 (summary_vec)...")
        results_direct = run_benchmark_for_table_with_embeddings(
            "doc_images_direct",
            create_search_wrapper(search_direct_table, "summary"),
            benchmark_data,
            all_embeddings,
            pg_client
        )
        all_results.update(results_direct)
        
    elif choice == "2":
        # 测试 detail_vec - 对比两张表
        print("\n" + "="*80)
        print("测试 detail_vec (对比 context 表 vs direct 表)")
        print("="*80)
        
        print("\n[4.1] 测试 doc_images_context 表 (detail_vec)...")
        results_context = run_benchmark_for_table_with_embeddings(
            "doc_images_context",
            create_search_wrapper(search_context_table, "detail"),
            benchmark_data,
            all_embeddings,
            pg_client
        )
        all_results.update(results_context)
        
        print("\n[4.2] 测试 doc_images_direct 表 (detail_vec)...")
        results_direct = run_benchmark_for_table_with_embeddings(
            "doc_images_direct",
            create_search_wrapper(search_direct_table, "detail"),
            benchmark_data,
            all_embeddings,
            pg_client
        )
        all_results.update(results_direct)
        
    elif choice == "3":
        # 测试所有向量类型
        print("\n" + "="*80)
        print("开始完整测试（所有向量类型对比）")
        print("="*80)
        
        # summary_vec - context 表
        print("\n[4.1] 测试 doc_images_context 表 (summary_vec)...")
        results = run_benchmark_for_table_with_embeddings(
            "doc_images_context",
            create_search_wrapper(search_context_table, "summary"),
            benchmark_data,
            all_embeddings,
            pg_client
        )
        all_results.update(results)
        
        # summary_vec - direct 表
        print("\n[4.2] 测试 doc_images_direct 表 (summary_vec)...")
        results = run_benchmark_for_table_with_embeddings(
            "doc_images_direct",
            create_search_wrapper(search_direct_table, "summary"),
            benchmark_data,
            all_embeddings,
            pg_client
        )
        all_results.update(results)
        
        # detail_vec - context 表
        print("\n[4.3] 测试 doc_images_context 表 (detail_vec)...")
        results = run_benchmark_for_table_with_embeddings(
            "doc_images_context",
            create_search_wrapper(search_context_table, "detail"),
            benchmark_data,
            all_embeddings,
            pg_client
        )
        all_results.update(results)
        
        # detail_vec - direct 表
        print("\n[4.4] 测试 doc_images_direct 表 (detail_vec)...")
        results = run_benchmark_for_table_with_embeddings(
            "doc_images_direct",
            create_search_wrapper(search_direct_table, "detail"),
            benchmark_data,
            all_embeddings,
            pg_client
        )
        all_results.update(results)

    elif choice == "4":
        # 测试 RRF 融合 - 对比两张表
        print("\n" + "="*80)
        print("测试 RRF 融合 (对比 context 表 vs direct 表)")
        print("="*80)

        print("\n[4.1] 测试 doc_images_context 表 (RRF Fusion: summary + detail)...")
        results_context_rrf = run_benchmark_rrf_fusion(
            "doc_images_context",
            search_context_table,
            benchmark_data,
            all_embeddings,
            pg_client,
            rrf_k=60
        )
        all_results.update(results_context_rrf)

        print("\n[4.2] 测试 doc_images_direct 表 (RRF Fusion: summary + detail)...")
        results_direct_rrf = run_benchmark_rrf_fusion(
            "doc_images_direct",
            search_direct_table,
            benchmark_data,
            all_embeddings,
            pg_client,
            rrf_k=60
        )
        all_results.update(results_direct_rrf)

    elif choice == "5":
        # 测试所有模式（包括 RRF 融合）
        print("\n" + "="*80)
        print("开始完整测试（所有向量类型 + RRF 融合对比）")
        print("="*80)

        # summary_vec - context 表
        print("\n[5.1] 测试 doc_images_context 表 (summary_vec)...")
        results = run_benchmark_for_table_with_embeddings(
            "doc_images_context",
            create_search_wrapper(search_context_table, "summary"),
            benchmark_data,
            all_embeddings,
            pg_client
        )
        all_results.update(results)

        # summary_vec - direct 表
        print("\n[5.2] 测试 doc_images_direct 表 (summary_vec)...")
        results = run_benchmark_for_table_with_embeddings(
            "doc_images_direct",
            create_search_wrapper(search_direct_table, "summary"),
            benchmark_data,
            all_embeddings,
            pg_client
        )
        all_results.update(results)

        # detail_vec - context 表
        print("\n[5.3] 测试 doc_images_context 表 (detail_vec)...")
        results = run_benchmark_for_table_with_embeddings(
            "doc_images_context",
            create_search_wrapper(search_context_table, "detail"),
            benchmark_data,
            all_embeddings,
            pg_client
        )
        all_results.update(results)

        # detail_vec - direct 表
        print("\n[5.4] 测试 doc_images_direct 表 (detail_vec)...")
        results = run_benchmark_for_table_with_embeddings(
            "doc_images_direct",
            create_search_wrapper(search_direct_table, "detail"),
            benchmark_data,
            all_embeddings,
            pg_client
        )
        all_results.update(results)

        # RRF Fusion - context 表
        print("\n[5.5] 测试 doc_images_context 表 (RRF Fusion: summary + detail)...")
        results_context_rrf = run_benchmark_rrf_fusion(
            "doc_images_context",
            search_context_table,
            benchmark_data,
            all_embeddings,
            pg_client,
            rrf_k=60
        )
        all_results.update(results_context_rrf)

        # RRF Fusion - direct 表
        print("\n[5.6] 测试 doc_images_direct 表 (RRF Fusion: summary + detail)...")
        results_direct_rrf = run_benchmark_rrf_fusion(
            "doc_images_direct",
            search_direct_table,
            benchmark_data,
            all_embeddings,
            pg_client,
            rrf_k=60
        )
        all_results.update(results_direct_rrf)
    else:
        print("无效选项")
        pg_client.close()
        return
    
    # 打印汇总结果
    print_summary_results(all_results)
    
    # 保存结果
    output_path = os.path.join(
        project_root, "benchmark", "image_rag_results.json"
    )
    save_results(all_results, output_path)
    
    # 关闭连接
    pg_client.close()
    print("\n✓ 测试完成!")


if __name__ == "__main__":
    main()
