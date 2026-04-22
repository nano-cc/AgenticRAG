import fitz  # PyMuPDF
import os


def split_pdf_by_array(input_path, split_points):
    """
    根据给定的页码数组进行切分（左闭右开区间）
    :param input_path: 原始 PDF 路径
    :param split_points: 数组，如 [572] 表示第一份为 [0, 572)，第二份为 [572, end)
    """
    if not os.path.exists(input_path):
        print(f"错误：找不到文件 {input_path}")
        return

    src_doc = fitz.open(input_path)
    total_pages = len(src_doc)
    file_dir = os.path.dirname(input_path)
    file_basename = os.path.splitext(os.path.basename(input_path))[0]

    # 构建边界：[0, 572, total_pages]
    # 过滤、排序、去重
    valid_points = sorted(
        list(set([p for p in split_points if 0 < p < total_pages])))
    boundaries = [0] + valid_points + [total_pages]

    print(f"文档总页数: {total_pages}")
    print(f"切分区间定义 (左闭右开):")

    for i in range(len(boundaries) - 1):
        start = boundaries[i]      # 包含
        end = boundaries[i+1]      # 不包含

        # 核心逻辑：
        # insert_pdf 的 to_page 是包含的，所以为了实现 [start, end)
        # 我们传入的 to_page 必须是 end - 1
        new_doc = fitz.open()
        new_doc.insert_pdf(src_doc, from_page=start, to_page=end - 1)

        output_name = f"{file_basename}_part{i+1}_{start}_to_{end}.pdf"
        output_path = os.path.join(file_dir, output_name)

        new_doc.save(output_path)
        new_doc.close()

        # 打印日志确认区间
        print(
            f"  - Part {i+1}: 索引区间 [{start}, {end}) -> 实际物理页: {start+1} 到 {end}")

    src_doc.close()
    print("\n切分任务已按“右端点开区间”逻辑完成。")


if __name__ == "__main__":
    target_file = "/mnt/Data/projs/AgentProjs/UltimateRAG/data/pdfs/农药分析手册.pdf"

    # 硬编码切分点：
    # 填入 572，则第一份包含 0-571 (共572页)，第二份从 572 开始
    split_points = [260, 522, 735, 954, 1109, 1161]

    split_pdf_by_array(target_file, split_points)
