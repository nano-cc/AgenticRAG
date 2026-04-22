FROM python:3.12-slim

# 设置工作目录
WORKDIR /app

# 复制依赖并安装
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 设置环境变量
ENV PYTHONUNBUFFERED=1
ENV CHAINLIT_HOST=0.0.0.0
ENV CHAINLIT_PORT=8501

# 暴露 Chainlit 端口
EXPOSE 8501

# 运行 Chainlit 应用（代码通过 volume 挂载）
CMD ["chainlit", "run", "app.py", "--host", "0.0.0.0", "--port", "8501"]
