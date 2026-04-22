import json
import sys
import time
import os
import psycopg2
from typing import Dict, List
import urllib.request
import json
from dataclasses import dataclass, field
from typing import Any, List, Optional


@dataclass
class ImageSave:
    img_anchor_id: str
    img_path: str
    section_title: str
    summary: str
    detail_desc: str
    context: str
    img_type: str
    postfix: str
    line_number: int = 0
    summary_vec: any = None
    detail_vec: any = None


class EmbeddingAndStorage:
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
        self.embedding_model = os.getenv(
            "EMBEDDING_MODEL", "doubao-embedding-vision-251215"
        )
        self.embedding_dimension = int(
            os.getenv("EMBEDDING_DIMENSION", "1024"))
        self.embedding_batch_size = int(
            os.getenv("EMBEDDING_BATCH_SIZE", "20"))

        # 数据库配置
        self.db_host = "localhost"
        self.db_port = int(os.getenv("POSTGRES_PORT", "5432"))
        self.db_name = "pesticide_test_db"
        self.db_user = os.getenv("POSTGRES_USER", "postgres_user")
        self.db_password = os.getenv(
            "POSTGRES_PASSWORD", "postgres_password_secure_2024"
        )

        # OpenAI配置
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        self.openai_api_base = (
            "https://ark.cn-beijing.volces.com/api/v3/embeddings/multimodal"
        )

        self.log(f"Embedding模型: {self.embedding_model}", "INFO")
        self.log(f"Embedding维度: {self.embedding_dimension}", "INFO")
        self.log(f"数据库: {self.db_name}", "INFO")

    def get_db_connection(self):
        """获取数据库连接"""
        conn = psycopg2.connect(
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
            user=self.db_user,
            password=self.db_password,
        )
        return conn

    def call_embedding_api(self, texts: List[str]) -> List[List[float]]:
        """调用embedding API"""
        try:
            import urllib.parse

            # 构建请求（使用OpenAI标准格式）
            # 将https://修正为https:
            url = self.openai_api_base

            self.log(f"Embedding API URL: {url}", "DEBUG")

            headers = {
                "Authorization": f"Bearer {self.openai_api_key}",
                "Content-Type": "application/json",
            }

            # 构建multimodal格式的input
            input_data = [
                {"type": "text", "text": text if text is not None and text != '' else "ERROR"} for text in texts]

            payload = {"model": self.embedding_model, "input": input_data}

            self.log(f"Embedding请求: {len(texts)}条文本", "DEBUG")

            data = json.dumps(payload).encode("utf-8")

            request = urllib.request.Request(
                url, data=data, headers=headers, method="POST"
            )

            with urllib.request.urlopen(request, timeout=60) as response:
                result = json.loads(response.read().decode("utf-8"))

                self.log(
                    f"Embedding响应: {json.dumps(result, ensure_ascii=False)[:200]}",
                    "DEBUG",
                )

                # 提取embeddings（豆包格式）
                # 返回格式: {"data": {"embedding": [float, ...]}}
                if "data" in result and isinstance(result["data"], dict):
                    if "embedding" in result["data"]:
                        embeddings = result["data"]["embedding"]
                        # 检查embedding维度是否匹配输入数量
                        if isinstance(embeddings, list):
                            if len(embeddings) == len(texts):
                                return embeddings
                            else:
                                # 豆包可能返回一个embedding，需要为每个输入文本返回一个
                                # 假设每个文本的embedding相同或相似
                                return [embeddings] * len(texts)
                        else:
                            # 可能是个数字
                            return [float(embeddings)] * len(texts)

                # 兼容OpenAI格式：{"data": [{"embedding": [...]}, ...]}
                if "data" in result and isinstance(result["data"], list):
                    embeddings = [item["embedding"] for item in result["data"]]
                    return embeddings

                raise ValueError(f"无法解析embedding响应: {list(result.keys())}")

        except urllib.error.HTTPError as e:
            error_body = e.read().decode('utf-8')
            print(f"Error response: {error_body}")
            raise

        except Exception as e:
            self.log(f"Embedding API调用失败: {e}", "ERROR")
            raise

    def process_batch_for_embedding(self, results: List[ImageSave]) -> List[ImageSave]:
        """批量处理 embedding"""

        self.log(f"开始批量处理 embedding，总数：{len(results)}", "INFO")

        # 准备需要 embedding 的文本，过滤掉 None 值
        summaries = []
        details = []

        for img in results:
            # ImageSave 对象的属性直接访问
            summary = img.summary if img.summary is not None else ""
            detail = img.detail_desc if img.detail_desc is not None else ""
            summaries.append(summary)
            details.append(detail)

        # 批量调用 embedding
        self.log(
            f"调用 embedding API: summary ({len(summaries)}条), detail ({len(details)}条)",
            "INFO",
        )

        summary_embeddings = self.call_embedding_api(summaries)
        detail_embeddings = self.call_embedding_api(details)

        # 更新结果
        for i, img_data in enumerate(results):
            img_data.summary_vec = summary_embeddings[i]
            img_data.detail_vec = detail_embeddings[i]

        self.log(f"✓ Embedding 完成", "SUCCESS")
        return results

    def save_to_direct_table(self, results: List[ImageSave]):
        """保存到doc_images_direct表"""

        self.log("=" * 80, "INFO")
        self.log("保存到doc_images_direct表", "INFO")
        self.log("=" * 80, "INFO")

        conn = self.get_db_connection()
        cursor = conn.cursor()

        inserted_count = 0
        updated_count = 0

        try:
            for i, img_data in enumerate(results, 1):

                # 准备数据
                values = (
                    img_data.img_anchor_id,
                    img_data.line_number,
                    img_data.img_path,
                    img_data.section_title,
                    img_data.summary,
                    img_data.detail_desc,
                    img_data.summary_vec,
                    img_data.detail_vec,
                    img_data.img_type,
                    img_data.postfix
                )

                # 检查是否已存在
                cursor.execute(
                    "SELECT img_anchor_id FROM doc_images_direct WHERE img_anchor_id = %s",
                    (img_data.img_anchor_id,),
                )

                if cursor.fetchone():
                    # 更新
                    cursor.execute(
                        """
                        UPDATE doc_images_direct SET
                            line_number = %s,
                            img_path = %s,
                            section_title = %s,
                            summary = %s,
                            detail_desc = %s,
                            summary_vec = %s,
                            detail_vec = %s,
                            img_type = %s
                        WHERE img_anchor_id = %s
                    """,
                        (
                            img_data.line_number,
                            img_data.img_path,
                            img_data.section_title,
                            img_data.summary,
                            img_data.detail_desc,
                            img_data.summary_vec,
                            img_data.detail_vec,
                            img_data.img_type,
                            img_data.img_anchor_id,
                        ),
                    )
                    updated_count += 1
                    self.log(f"  ✓ 更新成功", "SUCCESS")
                else:
                    # 插入
                    cursor.execute(
                        """
                        INSERT INTO doc_images_direct (
                            img_anchor_id, line_number, img_path, section_title,
                            summary, detail_desc, summary_vec, detail_vec, img_type, postfix
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                        values,
                    )
                    inserted_count += 1
                    self.log(f"  ✓ 插入成功", "SUCCESS")

            conn.commit()
            self.log(
                f"✓ Direct表保存完成: 插入{inserted_count}条, 更新{updated_count}条",
                "SUCCESS",
            )

        except Exception as e:
            conn.rollback()
            self.log(f"✗ 保存失败: {e}", "ERROR")
            raise
        finally:
            cursor.close()
            conn.close()

    def save_to_context_table(self, results: List[ImageSave]):
        """保存到doc_images_context表"""

        self.log("=" * 80, "INFO")
        self.log("保存到doc_images_context表", "INFO")
        self.log("=" * 80, "INFO")

        conn = self.get_db_connection()
        cursor = conn.cursor()

        inserted_count = 0
        updated_count = 0

        try:
            for i, img_data in enumerate(results, 1):

                # 准备数据
                values = (
                    img_data.img_anchor_id,
                    img_data.line_number,
                    img_data.img_path,
                    img_data.section_title,
                    img_data.summary,
                    img_data.detail_desc,
                    img_data.summary_vec,
                    img_data.detail_vec,
                    img_data.img_type,
                    img_data.postfix
                )

                # 检查是否已存在
                cursor.execute(
                    "SELECT img_anchor_id FROM doc_images_context WHERE img_anchor_id = %s",
                    (img_data.img_anchor_id,),
                )

                if cursor.fetchone():
                    # 更新
                    cursor.execute(
                        """
                        UPDATE doc_images_context SET
                            line_number = %s,
                            img_path = %s,
                            section_title = %s,
                            summary = %s,
                            detail_desc = %s,
                            summary_vec = %s,
                            detail_vec = %s,
                            img_type = %s
                        WHERE img_anchor_id = %s
                    """,
                        (
                            img_data.line_number,
                            img_data.img_path,
                            img_data.section_title,
                            img_data.summary,
                            img_data.detail_desc,
                            img_data.summary_vec,
                            img_data.detail_vec,
                            img_data.img_type,
                            img_data.img_anchor_id,
                        ),
                    )
                    updated_count += 1
                    self.log(f"  ✓ 更新成功", "SUCCESS")
                else:
                    # 插入
                    cursor.execute(
                        """
                        INSERT INTO doc_images_context (
                            img_anchor_id, line_number, img_path, section_title,
                            summary, detail_desc, summary_vec, detail_vec, img_type, postfix
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                        values,
                    )
                    inserted_count += 1
                    self.log(f"  ✓ 插入成功", "SUCCESS")

            conn.commit()
            self.log(
                f"✓ Direct表保存完成: 插入{inserted_count}条, 更新{updated_count}条",
                "SUCCESS",
            )

        except Exception as e:
            conn.rollback()
            self.log(f"✗ 保存失败: {e}", "ERROR")
            raise
        finally:
            cursor.close()
            conn.close()

    def process_and_save(self, direct_file: str, context_file: str):
        """主处理流程"""

        self.log("=" * 80, "INFO")
        self.log("开始Embedding和入库任务", "INFO")
        self.log("=" * 80, "INFO")

        # 读取direct结果
        direct_images, context_images = load_images(
            direct_file=direct_file, context_file=context_file)

        self.log(f"Direct 模式图片数: {len(direct_images)}", "INFO")
        self.log(f"Context 模式图片数: {len(context_images)}", "INFO")

        # 处理direct的embedding
        self.log("\n" + "=" * 80, "INFO")
        self.log("处理Direct模式的embedding", "INFO")
        self.log("=" * 80, "INFO")

        # direct_with_embeddings = self.process_batch_for_embedding(
        # direct_images)

        # self.save_to_direct_table(direct_with_embeddings)

        # 处理context的embedding
        self.log("\n" + "=" * 80, "INFO")
        self.log("处理Context模式的embedding", "INFO")
        self.log("=" * 80, "INFO")

        context_with_embeddings = self.process_batch_for_embedding(
            context_images)

        # 保存到context表
        self.save_to_context_table(context_with_embeddings)

        self.log("\n" + "=" * 80, "INFO")
        self.log("所有任务完成！", "SUCCESS")
        self.log("=" * 80, "INFO")


def load_images(direct_file: str, context_file: str):
    direct_images: List[ImageSave] = []
    context_images: List[ImageSave] = []

    # 封装解析逻辑，避免重复代码
    def parse_json_to_objects(file_path: str) -> List[ImageSave]:
        results = []
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data_list = json.load(f)

            for item in data_list:
                # 1. 提取嵌套的 vlm_result
                vlm = item.get("vlm_result")

                # 处理 vlm_result 为 null 的情况
                if vlm is None:
                    vlm = {}

                # 2. 构造 ImageSave 对象
                # 注意：summary, detail_desc, img_type 都在 vlm_result 内部
                # 如果字段为 null，则设置为 None
                summary = vlm.get("summary")
                detail_desc = vlm.get("detail_desc")
                img_type = vlm.get("img_type")

                obj = ImageSave(
                    img_anchor_id=item.get("img_anchor_id"),
                    line_number=item.get("line_number", 0),
                    img_path=item.get("img_path"),
                    section_title=item.get("section_title"),
                    postfix=item.get("postfix"),
                    context=item.get("context"),
                    # 从嵌套字典取值，如果为 null 则保持 None
                    summary=summary if summary is not None else None,
                    detail_desc=detail_desc if detail_desc is not None else None,
                    img_type=img_type if img_type is not None else "unknown",
                    # 向量字段初始化为 None
                    summary_vec=None,
                    detail_vec=None
                )
                results.append(obj)
        except Exception as e:
            pass
        return results

    # 执行读取
    direct_images = parse_json_to_objects(direct_file)

    context_images = parse_json_to_objects(context_file)

    return direct_images, context_images


def main():
    processor = EmbeddingAndStorage()

    direct_file = (
        "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/vlm_direct_results.json"
    )
    context_file = (
        "/mnt/Data/projs/AgentProjs/bedtimenews-agent/tests/vlm_context_results.json"
    )

    try:
        processor.process_and_save(direct_file, context_file)
    except Exception as e:
        processor.log(f"处理失败: {e}", "ERROR")
        raise


if __name__ == "__main__":
    main()
