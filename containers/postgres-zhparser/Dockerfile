# 基于 pgvector 镜像构建，添加 zhparser 中文分词扩展
FROM pgvector/pgvector:pg17

# 安装依赖
RUN apt-get update && apt-get install -y \
    wget \
    build-essential \
    postgresql-server-dev-17 \
    libicu-dev \
    libscws-dev \
    && rm -rf /var/lib/apt/lists/*

# 安装 scws (Simple Chinese Word Segmentation)
RUN cd /tmp && \
    wget https://github.com/hooj0/scws/releases/download/v1.2.3/scws-1.2.3.tar.bz2 && \
    tar -xjf scws-1.2.3.tar.bz2 && \
    cd scws-1.2.3 && \
    ./configure && \
    make && \
    make install && \
    ldconfig

# 克隆并编译 zhparser
RUN cd /tmp && \
    wget https://github.com/amutu/zhparser/archive/refs/heads/master.zip -O zhparser.zip && \
    unzip zhparser.zip && \
    cd zhparser-master && \
    make && \
    make install

# 设置 zhparser 预加载
RUN echo "shared_preload_libraries = 'zhparser'" >> /usr/share/postgresql/17/postgresql.conf.sample
