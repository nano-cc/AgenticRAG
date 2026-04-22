FROM python:3.12-slim

# 安装系统依赖和编译工具
RUN apt-get update && apt-get install -y \
    curl \
    gcc \
    g++ \
    make \
    python3-dev \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# 设置工作目录
WORKDIR /app

# 复制依赖并安装
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 创建日志目录
RUN mkdir -p /var/log/celery

# 设置环境变量
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app
ENV CELERY_MODE=worker

# 启动命令（代码通过 volume 挂载）
CMD ["sh", "-c", "celery -A src.tasks.celery_app worker --loglevel=info --concurrency=4"]
