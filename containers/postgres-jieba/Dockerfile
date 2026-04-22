# 基于 pgvector 镜像构建，添加 pg_jieba 中文分词扩展
FROM pgvector/pgvector:pg17

# 安装依赖
RUN apt-get update && apt-get install -y \
    unzip \
    build-essential \
    cmake \
    postgresql-server-dev-17 \
    libboost-dev \
    && rm -rf /var/lib/apt/lists/*

# 复制预先下载的文件
COPY cppjieba.tar.gz /tmp/cppjieba.tar.gz
COPY pg_jieba.zip /tmp/pg_jieba.zip
COPY dict/ /tmp/dict/

# 编译安装 cppjieba (pg_jieba 的依赖) - 只安装头文件
RUN cd /tmp && \
    tar -xzf cppjieba.tar.gz && \
    cd cppjieba-5.3.0 && \
    cp -r include/* /usr/local/include/ && \
    mkdir -p /usr/local/include/limonp && \
    cp -r deps/limonp/limonp/* /usr/local/include/limonp/

# 编译安装 pg_jieba
RUN cd /tmp && \
    unzip pg_jieba.zip && \
    cd pg_jieba-master && \
    mkdir -p libjieba/dict && \
    cp /tmp/dict/* libjieba/dict/ && \
    mkdir build && cd build && \
    cmake -DPostgreSQL_TYPE_INCLUDE_DIR=/usr/include/postgresql/17/server .. && \
    make && \
    make install

# 设置 pg_jieba 预加载
RUN echo "shared_preload_libraries = 'pg_jieba'" >> /usr/share/postgresql/17/postgresql.conf.sample
