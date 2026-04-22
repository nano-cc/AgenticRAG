#!/bin/bash
# PostgreSQL 中文全文检索命令行工具 - 快速启动脚本

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
COMPOSE_FILE="$PROJECT_DIR/docker-compose-jieba-test.yml"

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║          PostgreSQL + pg_jieba 中文全文检索                     ║"
echo "║                   命令行工具                                    ║"
echo "╚════════════════════════════════════════════════════════════════╝"
echo ""

# 检查容器是否运行
if ! docker ps --format '{{.Names}}' | grep -q "pesticide-jieba-test"; then
    echo "⚠️  检测到 pg_jieba 容器未运行"
    echo ""
    
    # 检查 docker-compose 文件是否存在
    if [ ! -f "$COMPOSE_FILE" ]; then
        echo "❌ 错误：找不到 $COMPOSE_FILE"
        exit 1
    fi
    
    echo "📦 正在启动 PostgreSQL + pg_jieba 容器..."
    cd "$PROJECT_DIR"
    docker compose -f "$COMPOSE_FILE" up -d
    
    echo ""
    echo "⏳ 等待 PostgreSQL 就绪..."
    sleep 5
    
    # 检查容器是否成功启动
    if ! docker ps --format '{{.Names}}' | grep -q "pesticide-jieba-test"; then
        echo "❌ 容器启动失败，请检查日志"
        docker compose -f "$COMPOSE_FILE" logs
        exit 1
    fi
    
    echo "✓ 容器已启动"
    echo ""
fi

# 检查虚拟环境
VENV_PYTHON="$PROJECT_DIR/.venv/bin/python"
if [ ! -f "$VENV_PYTHON" ]; then
    echo "❌ 错误：找不到虚拟环境 $VENV_PYTHON"
    exit 1
fi

# 运行命令行工具
echo "🚀 启动命令行工具..."
echo ""
"$VENV_PYTHON" "$SCRIPT_DIR/search_cli.py"
