from ollama import chat
import numpy as np
import os
import re
import json
import base64
import httpx

# === 配置参数 ===
OLLAMA_API_URL = "http://127.0.0.1:11434/api/chat"
MODEL_NAME = "qwen3.5:4b"

# --- 修改点 1: 填入你的 Markdown 绝对路径 ---
MD_FILE_PATH = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/data/农药制剂与加工/full.md"
MAX_IMAGES = 10


def get_image_base64(img_path):
    with open(img_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')


def extract_sections_with_images(md_text):
    """
    按标题层级切分并定位图片相对路径，同时统计上下文长度信息
    返回: (提取的数据列表, 统计字典)
    """
    img_pattern = r'!\[.*?\]\((images/.*?)\)'
    extracted_data = []
    # 存储所有截取的上下文长度
    context_lengths = []

    # 按照标题层级切分
    parts = re.split(r'\n(?=# )', md_text)

    for part in parts:
        found_imgs = re.findall(img_pattern, part)
        if found_imgs:
            # 替换图片链接为占位符，得到纯文本上下文
            context = re.sub(img_pattern, "[图片位置]", part).strip()
            char_count = len(context)
            context_lengths.append(char_count)

            for img_path in found_imgs:
                extracted_data.append({
                    "context": context,
                    "context_char_count": char_count,
                    "img_rel_path": img_path
                })

    # 计算统计指标
    stats = {
        "count": len(context_lengths),
        "max": max(context_lengths) if context_lengths else 0,
        "min": min(context_lengths) if context_lengths else 0,
        "avg": round(sum(context_lengths) / len(context_lengths), 2) if context_lengths else 0
    }

    return extracted_data, stats


def call_vlm(prompt: str, img_base64: str) -> str:
    try:
        response = chat(
            model=MODEL_NAME,
            messages=[
                {
                    "role": "user",
                    "content": prompt,
                    "images": [img_base64]
                }
            ]
        )

        return response["message"]["content"]

    except Exception as e:
        raise RuntimeError(f"Ollama VLM 调用失败: {e}")


def main():
    if not os.path.exists(MD_FILE_PATH):
        print(f"错误：找不到文件 {MD_FILE_PATH}")
        return

    # --- 修改点 2: 动态获取 MD 所在的文件夹绝对路径 ---
    # 这样不管你的 MD 在哪，都会去它同级的 images/ 目录下找图
    md_dir = os.path.dirname(os.path.abspath(MD_FILE_PATH))

    with open(MD_FILE_PATH, 'r', encoding='utf-8') as f:
        md_content = f.read()

    all_items, stats = extract_sections_with_images(md_content)
    process_items = all_items[:MAX_IMAGES]

    results = []

    for i, item in enumerate(process_items):
        # --- 修改点 3: 拼接绝对路径 ---
        img_rel_path = item['img_rel_path']
        full_img_path = os.path.join(md_dir, img_rel_path)

        context = item['context']

        print(f"\n{'='*20} 处理第 {i+1} 张图片 {'='*20}")
        print(f"[Step 1] 物理路径确认: {full_img_path}")

        if not os.path.exists(full_img_path):
            print(f"跳过：图片文件不存在 {full_img_path}")
            continue

        print(f"[Step 2] 截取上下文内容:\n{context[:150]}...")

        prompt = (
            f"请结合以下文档上下文，详细描述这张图片的内容，并解释它在文档中的作用。\n\n"
            f"文档上下文：\n{context}\n\n"
            f"请给出详细的描述和分析："
        )

        img_b64 = get_image_base64(full_img_path)
        vlm_description = call_vlm(prompt, img_b64)

        print(f"[Step 3] 提示词格式化完成。")
        print(f"[Step 4] VLM 返回描述:\n{vlm_description}")

        results.append({
            "image_id": i + 1,
            "image_abs_path": full_img_path,
            "context_used": context,
            "formatted_prompt": prompt,
            "vlm_output": vlm_description
        })

    # 结果保存到 MD 同级目录下
    output_json = os.path.join(md_dir, "vlm_results.json")
    with open(output_json, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print(f"\n处理完毕，JSON 已生成至: {output_json}")


if __name__ == "__main__":
    main()
