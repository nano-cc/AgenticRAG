# Backend + Celery 联调测试指南

## 📋 测试接口

### 1. 测试 Celery Worker 是否在线

```bash
curl http://localhost:8000/test/celery/ping
```

**预期响应**:
```json
{
  "status": "online",
  "workers": ["celery@container_id"],
  "worker_count": 1
}
```

---

### 2. 测试 Redis Stream 连接

```bash
curl http://localhost:8000/test/redis/stream
```

**预期响应**:
```json
{
  "status": "connected",
  "stream_name": "celery_test_results",
  "length": 0,
  "recent_messages": []
}
```

---

### 3. 测试 Backend → Celery 任务调用

```bash
# 发送测试任务（延迟 2 秒）
curl -X POST http://localhost:8000/test/task \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello Celery", "delay": 2}'
```

**预期响应**:
```json
{
  "task_id": "xxx-xxx-xxx",
  "status": "success",
  "message": "Celery completed: Hello Celery",
  "result": {
    "task_id": "xxx-xxx-xxx",
    "status": "success",
    "message": "Celery completed: Hello Celery",
    "timestamp": "1234567890"
  },
  "elapsed_time": 2.5
}
```

---

### 4. 查询任务状态

```bash
curl http://localhost:8000/test/task/{task_id}
```

**预期响应**:
```json
{
  "task_id": "xxx-xxx-xxx",
  "status": "SUCCESS",
  "ready": true,
  "successful": true,
  "result": {"status": "success", "message": "..."}
}
```

---

## 🔍 测试流程

```
1. 启动所有服务
   docker compose up -d backend celery-worker

2. 测试 Celery Worker 在线状态
   curl http://localhost:8000/test/celery/ping

3. 发送测试任务
   curl -X POST http://localhost:8000/test/task -d '{"message": "test", "delay": 2}'

4. 查看 Redis Stream
   curl http://localhost:8000/test/redis/stream

5. 查看日志
   docker logs -f pesticideRAG-backend
   docker logs -f pesticideRAG-celery-worker
```

---

## 📊 数据流程图

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐     ┌──────────────┐
│  测试接口    │ ──▶ │   Backend    │ ──▶ │    Redis    │ ◀─▶ │   Celery     │
│ /test/task  │     │  (FastAPI)   │     │   Stream    │     │   (Worker)   │
└─────────────┘     └──────────────┘     └─────────────┘     └──────────────┘
                           │                    │                    │
                           │ 1. POST /test/task │                    │
                           │    {message, delay}│                    │
                           │                    │                    │
                           │ 2. delay(task)     │                    │
                           │───────────────────▶│                    │
                           │    (Redis Broker)  │                    │
                           │                    │ 3. 获取任务        │
                           │                    │◀───────────────────│
                           │                    │ 4. 执行任务        │
                           │                    │                    │
                           │                    │ 5. xadd() 写入结果 │
                           │                    │───────────────────▶│
                           │ 6. xread() 读取结果│                    │
                           │◀───────────────────│                    │
                           │                    │                    │
                           │ 7. 返回 JSON 响应   │                    │
                           │◀───────────────────┘                    │
```

---

## ⚠️ 常见问题

### 1. Celery Worker 不在线

```bash
# 检查容器状态
docker compose ps celery-worker

# 查看日志
docker logs pesticideRAG-celery-worker

# 重启服务
docker compose restart celery-worker backend
```

### 2. Redis Stream 无数据

```bash
# 手动查看 Redis
docker exec pesticideRAG-redis redis-cli XRANGE celery_test_results - +

# 检查 Redis 连接
docker exec pesticideRAG-redis redis-cli PING
```

### 3. 任务一直 PENDING

```bash
# 检查 Celery Worker 是否在运行
docker logs pesticideRAG-celery-worker | grep "ready"

# 检查任务队列
docker exec pesticideRAG-redis redis-cli LLEN celery
```

---

## 🎯 成功标志

- ✅ `/test/celery/ping` 返回 `status: "online"`
- ✅ `/test/task` POST 请求在 delay 秒后返回 `status: "success"`
- ✅ `/test/redis/stream` 显示最近的消息
- ✅ Celery Worker 日志显示任务执行完成
