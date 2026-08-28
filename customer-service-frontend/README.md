# 教育智能客服前端

面向学员的客服工作台，直接调用 `customer-service-backend` 提供的会话接口。当前支持新建和切换会话、读取历史消息与会话状态、普通或 SSE 流式消息、快捷问题、从当前学员已有数据中选择订单/班次，以及任务槽位和执行轨迹观察。订单和班次的内部 ID 由系统自动携带，用户无需填写。

## 本地运行

先启动客服后端（默认监听 `127.0.0.1:18081`），再运行：

```powershell
npm install
npm run dev
```

打开 <http://localhost:3000>。开发服务器会把 `/customer-service-api/*` 代理到 `http://127.0.0.1:18081/*`，浏览器无需额外处理跨域。

## 配置后端地址

部署或连接其他环境时，复制 `.env.example` 为 `.env.local`，并设置：

```dotenv
NEXT_PUBLIC_CUSTOMER_SERVICE_API_BASE_URL=https://your-customer-service.example.com
```

该地址应指向 `customer-service-backend`，不要指向 `edu-data`；客服后端会自行调用数据服务。

## 校验

```powershell
npm run build
```

学员 ID 通过 `X-User-Id` 请求头传递，当前后端要求它是数字。
