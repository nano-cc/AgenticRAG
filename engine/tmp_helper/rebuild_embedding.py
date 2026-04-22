"""
重新对 doc_images_context 表中的图片进行 embedding 并更新数据库

流程：
1. 读取所有图片数据
2. 预览确认
3. 重新 embedding
4. 更新数据库
"""

import sys
import os

# 添加项目根目录到 sys.path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from engine.embedding.embedding_service import EmbeddingService
import psycopg2
from typing import List, Tuple, Optional
import math


# 数据库配置
DB_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "dbname": "pesticide_test_db",
    "user": "postgres_user",
    "password": "postgres_password_secure_2024",
}


def get_connection():
    """获取数据库连接"""
    return psycopg2.connect(**DB_CONFIG)


def fetch_all_images(table_name: str = "doc_images_context") -> List[dict]:
    """
    从指定表中读取所有图片数据

    Args:
        table_name: 表名，可选 "doc_images_context" 或 "doc_images_direct"

    Returns:
        图片数据列表
    """
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT
                    img_anchor_id,
                    img_path,
                    section_title,
                    summary,
                    detail_desc,
                    context,
                    img_type,
                    postfix,
                    line_number
                FROM {table_name}
                ORDER BY id
            """)

            columns = ['img_anchor_id', 'img_path', 'section_title', 'summary',
                       'detail_desc', 'context', 'img_type', 'postfix', 'line_number']

            results = []
            for row in cur.fetchall():
                results.append(dict(zip(columns, row)))

            return results
    finally:
        conn.close()


def preview_images(images: List[dict], limit: int = 5):
    """
    预览图片数据
    
    Args:
        images: 图片数据列表
        limit: 预览数量
    """
    print("=" * 80)
    print(f"图片数据预览 (共 {len(images)} 条，显示前 {limit} 条)")
    print("=" * 80)
    
    for i, img in enumerate(images[:limit], 1):
        print(f"\n[{i}] 图片 ID: {img['img_anchor_id'][:50]}...")
        print(f"    图片路径：{img['img_path']}")
        print(f"    章节标题：{img['section_title']}")
        print(f"    概述长度：{len(img['summary']) if img['summary'] else 0} 字符")
        print(f"    详情长度：{len(img['detail_desc']) if img['detail_desc'] else 0} 字符")
        print(f"    图片类型：{img['img_type']}")
        
        # 显示摘要和详情的部分内容
        if img['summary']:
            print(f"    概述预览：{img['summary'][:100]}...")
        if img['detail_desc']:
            print(f"    详情预览：{img['detail_desc'][:100]}...")
    
    print("\n" + "=" * 80)
    
    # 统计信息
    has_summary = sum(1 for img in images if img['summary'])
    has_detail = sum(1 for img in images if img['detail_desc'])
    
    print(f"统计信息:")
    print(f"  - 总图片数：{len(images)}")
    print(f"  - 有概述的图片：{has_summary}")
    print(f"  - 有详情的图片：{has_detail}")
    print("=" * 80)


def cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """
    计算两个向量的余弦相似度
    
    Args:
        vec1: 向量 1
        vec2: 向量 2
    
    Returns:
        余弦相似度值，范围 [-1, 1]，1 表示完全相同
    """
    if len(vec1) != len(vec2):
        raise ValueError(f"向量维度不匹配：{len(vec1)} vs {len(vec2)}")
    
    dot_product = sum(a * b for a, b in zip(vec1, vec2))
    norm1 = math.sqrt(sum(a * a for a in vec1))
    norm2 = math.sqrt(sum(b * b for b in vec2))
    
    if norm1 == 0 or norm2 == 0:
        return 0.0
    
    return dot_product / (norm1 * norm2)


def fetch_all_images_with_vectors(table_name: str = "doc_images_context") -> List[dict]:
    """
    从指定表中读取所有图片数据（包含向量）
    
    Args:
        table_name: 表名，可选 "doc_images_context" 或 "doc_images_direct"
    
    Returns:
        图片数据列表（包含 summary_vec 和 detail_vec）
    """
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT 
                    img_anchor_id,
                    img_path,
                    section_title,
                    summary,
                    detail_desc,
                    summary_vec,
                    detail_vec,
                    img_type,
                    postfix,
                    line_number
                FROM {table_name}
                ORDER BY id
            """)
            
            columns = ['img_anchor_id', 'img_path', 'section_title', 'summary', 
                       'detail_desc', 'summary_vec', 'detail_vec', 'img_type', 
                       'postfix', 'line_number']
            
            results = []
            for row in cur.fetchall():
                img_dict = dict(zip(columns, row))
                
                # 将向量字符串转换为列表
                if img_dict['summary_vec']:
                    # 解析 "[0.1,0.2,...]" 格式
                    vec_str = img_dict['summary_vec'].strip('[]')
                    img_dict['summary_vec'] = [float(x) for x in vec_str.split(',')]
                else:
                    img_dict['summary_vec'] = None
                    
                if img_dict['detail_vec']:
                    vec_str = img_dict['detail_vec'].strip('[]')
                    img_dict['detail_vec'] = [float(x) for x in vec_str.split(',')]
                else:
                    img_dict['detail_vec'] = None
                
                results.append(img_dict)
            
            return results
    finally:
        conn.close()


def analyze_adjacent_images_similarity(table_name: str = "doc_images_context", limit: int = None):
    """
    读取数据库中全部图片，计算相邻两张图片向量之间的相似度
    
    Args:
        table_name: 表名，可选 "doc_images_context" 或 "doc_images_direct"
        limit: 限制分析的图片数量（None 表示全部）
    
    Returns:
        相似度分析结果字典
    """
    print("=" * 80)
    print("相邻图片向量相似度分析")
    print("=" * 80)
    
    # 读取所有图片（包含向量）
    print("\n[1] 读取数据库中的图片数据（包含向量）...")
    images = fetch_all_images_with_vectors(table_name)
    
    if limit:
        images = images[:limit]
        print(f"✓ 读取到 {len(images)} 条图片数据（限制：{limit}）")
    else:
        print(f"✓ 读取到 {len(images)} 条图片数据")
    
    # 检查是否有向量数据
    has_summary_vec = sum(1 for img in images if img['summary_vec'])
    has_detail_vec = sum(1 for img in images if img['detail_vec'])
    
    print(f"  - 有 summary_vec 的图片：{has_summary_vec}")
    print(f"  - 有 detail_vec 的图片：{has_detail_vec}")
    
    if has_summary_vec < 2 and has_detail_vec < 2:
        print("✗ 向量数据不足，无法计算相似度")
        return None
    
    # 计算相邻图片的相似度
    print("\n[2] 计算相邻图片向量相似度...")
    
    summary_similarities = []
    detail_similarities = []
    
    for i in range(len(images) - 1):
        img1 = images[i]
        img2 = images[i + 1]
        
        # 计算 summary 向量相似度
        if img1['summary_vec'] and img2['summary_vec']:
            sim = cosine_similarity(img1['summary_vec'], img2['summary_vec'])
            summary_similarities.append({
                'index': i,
                'img1_id': img1['img_anchor_id'][:20] + '...',
                'img2_id': img2['img_anchor_id'][:20] + '...',
                'img1_title': img1['section_title'],
                'img2_title': img2['section_title'],
                'similarity': sim
            })
        
        # 计算 detail 向量相似度
        if img1['detail_vec'] and img2['detail_vec']:
            sim = cosine_similarity(img1['detail_vec'], img2['detail_vec'])
            detail_similarities.append({
                'index': i,
                'img1_id': img1['img_anchor_id'][:20] + '...',
                'img2_id': img2['img_anchor_id'][:20] + '...',
                'img1_title': img1['section_title'],
                'img2_title': img2['section_title'],
                'similarity': sim
            })
    
    # 输出结果
    print("\n" + "=" * 80)
    print(f"【Summary 向量相邻相似度】({table_name})")
    print("=" * 80)
    
    if summary_similarities:
        print(f"\n共 {len(summary_similarities)} 对相邻图片:\n")
        
        # 按相似度排序
        sorted_summary = sorted(summary_similarities, key=lambda x: x['similarity'], reverse=True)
        
        # 显示最相似的 5 对
        print("最相似的 5 对:")
        for i, item in enumerate(sorted_summary[:5], 1):
            print(f"  [{i}] 相似度：{item['similarity']:.4f}")
            print(f"      图片 1: {item['img1_id']} - {item['img1_title']}")
            print(f"      图片 2: {item['img2_id']} - {item['img2_title']}")
            print()
        
        # 显示最不相似的 5 对
        print("最不相似的 5 对:")
        for i, item in enumerate(sorted_summary[-5:], 1):
            print(f"  [{i}] 相似度：{item['similarity']:.4f}")
            print(f"      图片 1: {item['img1_id']} - {item['img1_title']}")
            print(f"      图片 2: {item['img2_id']} - {item['img2_title']}")
            print()
        
        # 统计信息
        avg_sim = sum(item['similarity'] for item in summary_similarities) / len(summary_similarities)
        print(f"统计信息:")
        print(f"  - 平均相似度：{avg_sim:.4f}")
        print(f"  - 最高相似度：{max(item['similarity'] for item in summary_similarities):.4f}")
        print(f"  - 最低相似度：{min(item['similarity'] for item in summary_similarities):.4f}")
    else:
        print("无 summary_vec 数据")
    
    print("\n" + "=" * 80)
    print(f"【Detail 向量相邻相似度】({table_name})")
    print("=" * 80)
    
    if detail_similarities:
        print(f"\n共 {len(detail_similarities)} 对相邻图片:\n")
        
        sorted_detail = sorted(detail_similarities, key=lambda x: x['similarity'], reverse=True)
        
        print("最相似的 5 对:")
        for i, item in enumerate(sorted_detail[:5], 1):
            print(f"  [{i}] 相似度：{item['similarity']:.4f}")
            print(f"      图片 1: {item['img1_id']} - {item['img1_title']}")
            print(f"      图片 2: {item['img2_id']} - {item['img2_title']}")
            print()
        
        print("最不相似的 5 对:")
        for i, item in enumerate(sorted_detail[-5:], 1):
            print(f"  [{i}] 相似度：{item['similarity']:.4f}")
            print(f"      图片 1: {item['img1_id']} - {item['img1_title']}")
            print(f"      图片 2: {item['img2_id']} - {item['img2_title']}")
            print()
        
        avg_sim = sum(item['similarity'] for item in detail_similarities) / len(detail_similarities)
        print(f"统计信息:")
        print(f"  - 平均相似度：{avg_sim:.4f}")
        print(f"  - 最高相似度：{max(item['similarity'] for item in detail_similarities):.4f}")
        print(f"  - 最低相似度：{min(item['similarity'] for item in detail_similarities):.4f}")
    else:
        print("无 detail_vec 数据")
    
    print("\n" + "=" * 80)
    
    return {
        'summary': summary_similarities,
        'detail': detail_similarities
    }


def confirm_execution() -> bool:
    """
    确认是否执行 embedding 和更新

    Returns:
        True 如果用户确认执行
    """
    print("\n是否继续执行 embedding 和数据库更新？")
    print("输入 'y' 或 'yes' 确认，其他键取消：")

    try:
        response = input("> ").strip().lower()
        return response in ['y', 'yes']
    except Exception:
        return False


def batch_embedding(embedding_service: EmbeddingService, texts: List[str], 
                    batch_size: int = 20) -> List[List[float]]:
    """
    批量 embedding，带进度显示
    
    Args:
        embedding_service: Embedding 服务实例
        texts: 文本列表
        batch_size: 批次大小
    
    Returns:
        embedding 向量列表
    """
    if not texts:
        return []
    
    all_embeddings = []
    total = len(texts)
    
    print(f"开始批量 embedding，共 {total} 条文本...")
    
    for i in range(0, total, batch_size):
        batch = texts[i:i + batch_size]
        batch_num = (i // batch_size) + 1
        total_batches = (total + batch_size - 1) // batch_size
        
        print(f"  处理批次 {batch_num}/{total_batches}...", end=" ", flush=True)
        
        batch_embeddings = embedding_service._call_embedding_api(batch)
        all_embeddings.extend(batch_embeddings)
        
        print(f"✓ 完成 {len(all_embeddings)}/{total}")
    
    return all_embeddings


def update_database(images: List[dict], summary_embeddings: List[List[float]],
                    detail_embeddings: List[List[float]], table_name: str = "doc_images_context"):
    """
    更新数据库中的 embedding 向量

    Args:
        images: 图片数据列表
        summary_embeddings: summary 的 embedding 列表
        detail_embeddings: detail_desc 的 embedding 列表
        table_name: 表名，可选 "doc_images_context" 或 "doc_images_direct"
    """
    conn = get_connection()
    try:
        updated_count = 0

        with conn.cursor() as cur:
            for i, img in enumerate(images):
                # 构建 embedding 字符串
                summary_vec = "[" + ",".join(map(str, summary_embeddings[i])) + "]"
                detail_vec = "[" + ",".join(map(str, detail_embeddings[i])) + "]"

                # 更新数据库
                cur.execute(f"""
                    UPDATE {table_name}
                    SET summary_vec = %s::vector,
                        detail_vec = %s::vector
                    WHERE img_anchor_id = %s
                """, (summary_vec, detail_vec, img['img_anchor_id']))

                updated_count += 1

                if updated_count % 10 == 0:
                    print(f"  已更新 {updated_count}/{len(images)} 条记录...")

        conn.commit()
        print(f"✓ 数据库更新完成，共更新 {updated_count} 条记录")

    except Exception as e:
        conn.rollback()
        print(f"✗ 更新失败：{e}")
        raise
    finally:
        conn.close()


def rebuild_images_embedding(table_name: str = "doc_images_context"):
    """
    重新对图片表中的图片进行 Embedding 并更新数据库
    
    流程：
    1. 读取所有图片数据
    2. 预览确认
    3. 重新 embedding
    4. 更新数据库
    
    Args:
        table_name: 表名，可选 "doc_images_context" 或 "doc_images_direct"
    """
    print("=" * 80)
    print(f"重新对 {table_name} 表中的图片进行 Embedding 并更新数据库")
    print("=" * 80)

    # 步骤 1: 读取所有图片数据
    print("\n[1] 读取数据库中的图片数据...")
    images = fetch_all_images(table_name)
    print(f"✓ 读取到 {len(images)} 条图片数据")

    # 步骤 2: 预览确认
    print("\n[2] 预览图片数据...")
    preview_images(images, limit=5)

    # 步骤 3: 确认执行
    print("\n[3] 确认执行...")
    if not confirm_execution():
        print("已取消操作")
        return

    # 步骤 4: 准备 embedding 数据
    print("\n[4] 准备 Embedding 数据...")
    summaries = [img['summary'] if img['summary'] else "" for img in images]
    details = [img['detail_desc'] if img['detail_desc'] else "" for img in images]

    print(f"  - Summary 文本：{len(summaries)} 条")
    print(f"  - Detail 文本：{len(details)} 条")

    # 步骤 5: 执行 embedding
    print("\n[5] 执行 Embedding...")
    embedding_service = EmbeddingService()

    print("\n--- Embedding Summary ---")
    summary_embeddings = batch_embedding(embedding_service, summaries, batch_size=20)

    print("\n--- Embedding Detail ---")
    detail_embeddings = batch_embedding(embedding_service, details, batch_size=20)

    # 步骤 6: 更新数据库
    print("\n[6] 更新数据库...")
    update_database(images, summary_embeddings, detail_embeddings, table_name)

    print("\n" + "=" * 80)
    print("✓ 全部完成!")
    print("=" * 80)


def main():
    """主函数 - 提供功能选择"""
    print("=" * 80)
    print("图片 Embedding 工具")
    print("=" * 80)
    print("\n请选择功能:")
    print("  1. 重新对 doc_images_context 表进行 Embedding 并更新数据库")
    print("  2. 重新对 doc_images_direct 表进行 Embedding 并更新数据库")
    print("  3. 分析 doc_images_context 表相邻图片向量相似度")
    print("  4. 分析 doc_images_direct 表相邻图片向量相似度")
    print("  5. 退出")
    
    choice = input("\n请输入选项 (1/2/3/4/5): ").strip()
    
    if choice == "1":
        rebuild_images_embedding(table_name="doc_images_context")
    elif choice == "2":
        rebuild_images_embedding(table_name="doc_images_direct")
    elif choice == "3":
        # 询问是否限制数量
        limit_input = input("限制分析数量（直接回车表示全部）: ").strip()
        limit = int(limit_input) if limit_input.isdigit() else None
        analyze_adjacent_images_similarity(table_name="doc_images_context", limit=limit)
    elif choice == "4":
        # 询问是否限制数量
        limit_input = input("限制分析数量（直接回车表示全部）: ").strip()
        limit = int(limit_input) if limit_input.isdigit() else None
        analyze_adjacent_images_similarity(table_name="doc_images_direct", limit=limit)
    elif choice == "5":
        print("再见!")
    else:
        print("无效选项")


if __name__ == "__main__":
    main()
