import base64
from openai import OpenAI

# ====== 你自己填写 ======
BASE_URL = "http://219.216.98.15:8000/v1"
API_KEY = "EMPTY"
MODEL_NAME = "qwen3.5-9b"
IMAGE_PATH = "/mnt/Data/projs/AgentProjs/bedtimenews-agent/data/农药制剂与加工/images/0e1cf65bc6f1e520b749f0e219c6986ecb206b2c54597f3858f82b125cef96ff.jpg"
# ======================

client = OpenAI(
    api_key=API_KEY,
    base_url=BASE_URL,
)

with open(IMAGE_PATH, "rb") as f:
    image_base64 = base64.b64encode(f.read()).decode("utf-8")

response = client.chat.completions.create(
    model=MODEL_NAME,
    messages=[
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": "请描述这张图片中的主要内容，并提取其中你能识别到的重要视觉信息。"
                },
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{image_base64}"
                    }
                }
            ]
        }
    ],
    temperature=0.2,
    max_tokens=512,
)

print("=== response ===")
print(response.choices[0].message.content)