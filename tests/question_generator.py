import json
import re
import sys
import time
import os
import base64
import urllib.request
from typing import Dict, List


class QuestionGenerator:
    def __init__(self):
        # 从.env读取配置
        self.load_config()

    def log(self, message: str, level: str = "INFO"):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{timestamp}] [{level}] {message}")
        sys.stdout.flush()

    def load_config(self):
        """从.env文件加载配置"""
        env_path = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/.env"

        with open(env_path, "r") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ[key] = value

        # 读取配置
        self.fast_model = os.getenv("FAST_MODEL", "doubao-seed-1-8-251228")
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        self.openai_api_base = os.getenv(
            "OPENAI_API_BASE", "https://ark.cn-beijing.volces.com/api/v3"
        )

        self.log(f"FAST_MODEL: {self.fast_model}", "INFO")
        self.log(f"API_BASE: {self.openai_api_base}", "INFO")

    def clean_context_for_image(self, context: str, target_img_id: str) -> str:
        """
        清理上下文：
        1. 将目标图片的markdown替换为[IMAGE]
        2. 删除其他所有图片的markdown标签
        """
        # 提取目标图片的文件名
        target_filename = target_img_id
        if "/" in target_filename:
            target_filename = target_filename.split("/")[-1]

        lines = context.split("\n")
        cleaned_lines = []

        for line in lines:
            # 检查这一行是否包含图片
            img_pattern = r"!\[.*?\]\(images/[^\)]+\)"
            matches = re.findall(img_pattern, line)

            if not matches:
                # 没有图片，保留原行
                cleaned_lines.append(line)
            else:
                # 有图片，检查是否是目标图片
                has_target = False
                for match in matches:
                    if target_filename in match:
                        # 这是目标图片，替换为[IMAGE]
                        cleaned_line = re.sub(img_pattern, "[IMAGE]", line)
                        cleaned_lines.append(cleaned_line)
                        has_target = True
                        break

                if not has_target:
                    # 这是其他图片，删除这一行（整行删除）
                    pass  # 不添加

        return "\n".join(cleaned_lines)

    def call_multimodal_llm(
        self, prompt: str, image_base64: str = None, timeout: int = 90
    ) -> str:
        """调用多模态LLM"""
        try:
            url = f"{self.openai_api_base}/chat/completions"

            headers = {
                "Authorization": f"Bearer {self.openai_api_key}",
                "Content-Type": "application/json",
            }

            messages = [{"role": "user", "content": prompt}]

            # 如果有图片，添加到messages
            if image_base64:
                messages[0]["content"] = [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"},
                    },
                ]

            payload = {
                "model": self.fast_model,
                "messages": messages,
                "temperature": 0.7,
                "max_tokens": 500,
            }

            data = json.dumps(payload).encode("utf-8")

            request = urllib.request.Request(
                url, data=data, headers=headers, method="POST"
            )

            with urllib.request.urlopen(request, timeout=timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
                return result["choices"][0]["message"]["content"]

        except Exception as e:
            self.log(f"多模态LLM调用失败: {e}", "ERROR")
            raise

    def get_image_base64(self, image_path: str) -> str:
        """读取图片并base64编码"""
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode("utf-8")

    def generate_questions_for_image(self, img_data: Dict) -> List[str]:
        """为单张图片生成3个问题"""

        # 清理上下文（保留目标图片，删除其他图片）
        cleaned_context = self.clean_context_for_image(
            img_data["context"], img_data["img_anchor_id"]
        )

        vlm_summary = img_data["vlm_result"].get("summary", "")
        vlm_detail = img_data["vlm_result"].get("detail_desc", "")

        # 读取图片用于多模态输入
        img_base64 = self.get_image_base64(img_data["img_full_path"])

        prompt = f"""基于以下文档上下文和图片，生成3个不同的自然语言检索查询。

文档上下文（目标图片位置用[IMAGE]标记，其他图片已删除）：
{cleaned_context}

图片概述：
{vlm_summary}

图片详细描述：
{vlm_detail}

请生成3个不同的自然语言检索查询，这些查询应该能够通过语义检索准确地找到这张图片。

关键要求：
1. 查询应该包含图片中的关键术语、概念、数据或对象名称
2. 查询应该像用户进行文档检索时使用的自然语言描述
3. 查询不需要是完整的问句，可以是关键词组合或短语
4. 查询应该能够与图片描述产生语义相似性
5. 避免使用"这张图片"、"图中"等指代词
6. 问题长度在5-40字之间

示例（正确）：
- 三角相图三个顶点
- 悬浮剂粒径分布
- 表面活性剂结构特征
- 正交试验设计表格
- 乳化剂分类

示例（错误 - 不要这样）：
- 这张图片是什么？（无法检索到图片）
- 请解释图片内容？（无法检索到图片）
- 图示说明了什么？（无法检索到图片）

请生成3个检索查询：
2. 问题长度在10-50字之间
3. 不要包含"图片"这个词，而是用具体的对象或概念
4. 问题应该简洁、明确、自然
5. 只返回3个问题，每个问题占一行，不要编号或其他说明

示例格式：
悬浮剂粒径分布要求是多少？
粒径分布图显示了什么信息？
颗粒粒径的合格范围是多少？

请生成3个问题："""

        try:
            start_time = time.time()
            response = self.call_multimodal_llm(
                prompt, image_base64=img_base64, timeout=120
            )
            elapsed = time.time() - start_time

            # 解析响应，提取3个问题
            questions = self.parse_questions(response)

            self.log(
                f"  ✓ 生成{len(questions)}个问题 (耗时: {elapsed:.2f}s)", "SUCCESS"
            )
            for q in questions:
                self.log(f"    - {q}", "DEBUG")

            return questions
        except Exception as e:
            self.log(f"生成问题失败: {e}", "ERROR")
            # 返回基于summary的备用检索查询
            if vlm_summary:
                # 提取关键词作为检索查询
                keywords = vlm_summary.replace("，", " ").replace("。", " ").split()
                queries = []
                for kw in keywords[:3]:
                    if len(kw) >= 2:
                        queries.append(kw)
                if len(queries) < 3:
                    queries.extend(
                        [vlm_summary[:20], vlm_summary[20:40], vlm_summary[40:60]]
                    )
                return queries[:3]
            return ["检索查询1", "检索查询2", "检索查询3"]

    def parse_questions(self, response: str) -> List[str]:
        """解析LLM响应，提取问题"""
        # 按行分割
        lines = response.strip().split("\n")

        questions = []
        for line in lines:
            # 移除编号前缀
            line = re.sub(r"^\d+[\.\)]\s*", "", line)
            # 移除特殊符号
            line = line.strip().strip("-").strip("*").strip("•")
            # 移除引号
            line = line.strip('"').strip("'").strip('"').strip("''")

            if line and len(line) >= 5:  # 至少5个字符
                questions.append(line)

        # 确保返回3个问题
        if len(questions) > 3:
            questions = questions[:3]
        elif len(questions) < 3:
            # 补充问题
            while len(questions) < 3 and questions:
                questions.append(questions[0])

        return questions

    def generate_questions(self, context_results: List[Dict]) -> List[Dict]:
        """为所有图片生成问题"""

        self.log("=" * 80, "INFO")
        self.log("开始生成检索查询集（多模态LLM）", "INFO")
        self.log("=" * 80, "INFO")

        all_questions = []

        for i, img_data in enumerate(context_results, 1):
            self.log(
                f"[{i}/{len(context_results)}] 生成问题: {img_data['img_anchor_id'][:50]}...",
                "INFO",
            )

            start_time = time.time()

            # 生成3个问题
            questions = self.generate_questions_for_image(img_data)

            elapsed = time.time() - start_time

            # 为每个问题创建一个条目
            for q_idx, question in enumerate(questions, 1):
                all_questions.append(
                    {
                        "question": question,
                        "ground_truth_img_id": img_data["img_anchor_id"],
                        "img_anchor_id": img_data["img_anchor_id"],
                        "img_path": img_data["img_path"],
                        "img_full_path": img_data["img_full_path"],
                        "section_title": img_data.get("section_title", ""),
                        "vlm_summary": img_data["vlm_result"].get("summary", ""),
                        "vlm_detail": img_data["vlm_result"].get("detail_desc", ""),
                        "question_index": q_idx,
                        "processing_time": elapsed,
                    }
                )

            self.log(f"  ✓ 完成，共生成{len(questions)}个问题", "SUCCESS")

            time.sleep(1)  # 避免请求过快

        return all_questions


def main():
    generator = QuestionGenerator()

    # 读取context模式的结果
    input_path = (
        "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/vlm_context_results.json"
    )
    output_path = (
        "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/test_questions.json"
    )

    generator.log(f"读取文件: {input_path}", "INFO")

    try:
        with open(input_path, "r", encoding="utf-8") as f:
            context_results = json.load(f)

        generator.log(f"成功加载 {len(context_results)} 张图片数据", "INFO")

        # 生成问题
        questions = generator.generate_questions(context_results)

        # 保存结果
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "total_images": len(context_results),
                    "total_questions": len(questions),
                    "questions": questions,
                },
                f,
                ensure_ascii=False,
                indent=2,
            )

        generator.log(f"✓ 测试问题集已保存: {output_path}", "SUCCESS")
        generator.log(f"✓ 总计生成 {len(questions)} 个测试问题 (每张图3个)", "SUCCESS")

        # 统计问题长度
        avg_length = sum(len(q["question"]) for q in questions) / len(questions)
        generator.log(f"  平均问题长度: {avg_length:.1f} 字", "INFO")

    except Exception as e:
        generator.log(f"✗ 处理失败: {e}", "ERROR")
        import traceback

        traceback.print_exc()
        raise


if __name__ == "__main__":
    main()
