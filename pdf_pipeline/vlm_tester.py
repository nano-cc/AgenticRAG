from ollama import chat
import base64
from pathlib import Path

MODEL_NAME = "qwen3.5:4b"


def test_ollama_connection():
    print("--- 正在测试 Ollama 联通性 ---")

    try:
        response = chat(
            model=MODEL_NAME,
            messages=[
                {
                    "role": "user",
                    "content": "你好，请回复‘收到’。"
                }
            ]
        )

        reply = response["message"]["content"]
        print(f"✅ 文本测试成功！模型回复: {reply}")

    except Exception as e:
        print(f"❌ Ollama 调用失败: {e}")
        return False

    return True


def test_multimodal_with_path(image_path: str):
    print("\n--- 测试多模态能力（图片路径方式）---")

    if not Path(image_path).exists():
        print(f"❌ 图片不存在: {image_path}")
        return

    try:
        response = chat(
            model=MODEL_NAME,
            messages=[
                {
                    "role": "user",
                    "content": "请描述这张图片内容",
                    "images": [image_path]
                }
            ]
        )

        reply = response["message"]["content"]
        print(f"✅ 多模态测试成功！模型回复: {reply}")

    except Exception as e:
        print(f"❌ 多模态调用失败: {e}")


def test_multimodal_with_base64(image_path: str):
    print("\n--- 测试多模态能力（Base64方式）---")

    try:
        with open(image_path, "rb") as f:
            img_b64 = base64.b64encode(f.read()).decode()

        response = chat(
            model=MODEL_NAME,
            messages=[
                {
                    "role": "user",
                    "content": "图中有什么？",
                    "images": [img_b64]
                }
            ]
        )

        reply = response["message"]["content"]
        print(f"✅ Base64多模态测试成功！模型回复: {reply}")

    except Exception as e:
        print(f"❌ Base64多模态调用失败: {e}")


if __name__ == "__main__":

    IMAGE_PATH = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/data/260-521/images/0a90a0dd85f4ea2f2aa4f04da4bd1b08b4ddf5ebfe0f894d1322383389112b21.jpg"  # 修改为你的图片路径

    if test_ollama_connection():
        # test_multimodal_with_path(IMAGE_PATH)
        # 如需测试 base64
        test_multimodal_with_base64(IMAGE_PATH)
