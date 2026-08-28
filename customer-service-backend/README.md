# 教育智能客服后端

这是一个独立于 `edu-data` 的 AI 客服后端。它负责自然语言理解、多轮任务推进、会话状态持久化和回复组织；课程、订单、学习、退款、工单等业务数据全部通过 `edu-data` 的 HTTP API 获取或修改，不直接访问业务数据库。

## 服务边界

```mermaid
flowchart LR
    UI[客服前端] -->|HTTP / SSE| CS[customer-service-backend :18081]
    CS -->|OpenAI 兼容协议| LLM[LLM]
    CS -->|异步 HTTP + X-User-Id| DATA[edu-data :8000]
    CS --> CDB[(客服会话数据库)]
    DATA --> EDB[(教育业务数据库)]
```

- 客服后端只保存会话消息、活跃任务、暂停任务栈、槽位和聚焦对象。
- `edu-data` 保存课程、订单、学习、退款、工单等业务事实。
- 两个服务的数据库不共享，AI 服务只能作为业务 API 的消费者。

## 内部架构

```mermaid
flowchart TB
    API[API 层] --> SVC[Service 层<br/>加载状态 / 保存状态]
    SVC --> ENG[Engine 层<br/>顶层调度]
    ENG --> PLAN[Plan 层<br/>本轮结构化规划]
    ENG --> TASK[Task 轨道<br/>YAML 流程推进]
    ENG --> KNOW[Knowledge 轨道<br/>业务数据 / FAQ / RAG]
    ENG --> CHAT[Chitchat 轨道<br/>业务边界兜底]
    TASK --> DOMAIN[Domain<br/>会话聚合根 / 任务栈 / 槽位]
    SVC --> REPO[Repository<br/>会话状态持久化]
    TASK --> INFRA[Infrastructure<br/>edu-data HTTP 客户端]
    KNOW --> INFRA
    PLAN --> LLM[OpenAI 兼容 LLM]
```

一次消息处理遵循：

```text
加载会话状态 → 接收文本/对象消息 → 本轮规划 → 白名单校验
→ 三轨之一执行 → 生成回复 → 更新状态 → 持久化
```

对象消息不经过 LLM 规划。如果存在活跃任务，它会直接补充当前任务槽位；否则系统会先澄清用户想对该对象执行什么操作。

## 目录结构

```text
app/
├── api/                 # HTTP、SSE、请求响应模型
├── services/            # 一次对话的事务边界
├── engine/
│   ├── planning/        # 规则 / OpenAI 规划器及白名单校验
│   ├── task/            # YAML 流程加载、推进和 action 注册
│   ├── knowledge/       # 实时数据、FAQ、未来 RAG 的入口
│   └── chitchat/        # 受业务范围约束的兜底
├── domain/              # 会话、消息、任务帧、规划结果
├── repositories/        # 会话仓储端口及 SQLAlchemy 实现
└── infrastructure/      # 配置、异步数据库、edu-data 客户端
config/flows/            # 可配置任务流程
tests/                   # 规划与多轮流程测试
```

## 已搭建的能力

- 会话创建、消息历史、当前状态查询
- 文本消息和订单/班次等业务对象消息
- 非流式回复和 SSE 流式回复
- OpenAI 兼容 LLM 结构化规划器，并在模型不可用时回退到规则规划器
- LLM 驱动的简短闲聊回复和业务范围约束
- 流程进行中区分槽位回答、闲聊、澄清请求和新任务切换
- 低置信度、非法任务流程的白名单校验和澄清兜底
- YAML 驱动的订单查询、学习进度、退款、工单流程
- 活跃任务暂停、嵌套任务栈恢复、任务取消
- 为前端提供当前学员已有订单和班次的可选业务对象，无需用户填写内部 ID
- SQLAlchemy 异步持久化；本地默认 SQLite，部署可切换 MySQL + aiomysql
- edu-data 调用超时、连接异常和业务错误转换
- 每轮规划及轨道执行耗时 trace

## HTTP 接口

所有会话接口都需要请求头 `X-User-Id`，其值直接透传给 `edu-data`：

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| `GET` | `/health` | 客服服务健康检查 |
| `POST` | `/api/v1/conversations` | 创建会话 |
| `GET` | `/api/v1/conversations/{id}/messages` | 获取历史消息 |
| `GET` | `/api/v1/conversations/{id}/state` | 获取活跃任务、槽位和暂停任务 |
| `GET` | `/api/v1/business-objects?objectType=order` | 获取当前学员可选择的订单对象 |
| `GET` | `/api/v1/business-objects?objectType=cohort` | 获取当前学员可选择的班次对象 |
| `POST` | `/api/v1/conversations/{id}/messages` | 非流式处理消息 |
| `POST` | `/api/v1/conversations/{id}/messages/stream` | SSE 流式处理消息 |

文本消息示例：

```json
{
  "messageType": "text",
  "text": "帮我查一下订单状态"
}
```

对象消息示例：

```json
{
  "messageType": "object",
  "object": {
    "object_type": "order",
    "object_id": "ORD000001",
    "label": "Python 课程订单",
    "data": {
      "orderId": 7,
      "orderNo": "ORD000001",
      "orderItemId": 11,
      "payableAmount": 1999
    }
  }
}
```

## 启动

先启动 `edu-data`，再进入本目录：

```bash
copy .env.example .env
uv sync
uv run -m app.main
```

- Swagger：`http://127.0.0.1:18081/docs`
- 客服健康检查：`http://127.0.0.1:18081/health`
- 默认数据服务：`http://127.0.0.1:8000`

代码默认 `PLANNER_PROVIDER=rule`，不需要模型密钥即可验证架构。本地 `.env` 配置为 `openai` 后，规划器会使用 `langchain-openai` 的结构化输出，闲聊也会由同一模型生成简短回复；LLM 输出仍会经过轨道和流程白名单校验，模型不可用时自动回退到规则实现。

## 新增任务流程

1. 在 `config/flows/` 新建 YAML，使用 `start`、`collect`、`action`、`end` 四种步骤。
2. 如需调用业务能力，在 `app/engine/task/actions/` 新增 action 并注册。
3. 在规划器允许的流程白名单中加入新流程意图。

流程定义决定“业务怎样走”，任务引擎只负责“怎样稳定推进”，因此新增或调整步骤不需要修改核心推进器。

## 已知未知与接口缺口

- `edu-data` 的订单详情现已返回订单明细和可退金额，客服后端会将它们转换为用户可读的订单选项；内部 `orderId`、`orderItemId` 由系统自动携带，不向用户索取。
- FAQ 当前只有最小内置兜底，RAG 的文档切分、向量库和重排器已留在 Knowledge 层，尚未选型。
- 规则规划器仅作为离线验证和模型异常时的降级实现；本地运行已启用 OpenAI 兼容模型。
- SSE 当前对完整回复做增量输出。接入支持原生流式输出的模型后，可在 Knowledge/Chitchat Provider 内进一步实现 token 级透传。
