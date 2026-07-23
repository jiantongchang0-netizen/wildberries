# WB Ad Intelligence

Wildberries 自有商品广告分析与竞品公开监控系统。项目包含 FastAPI API、Next.js 中文工作台、PostgreSQL/SQLite 持久化、Demo fixtures、规则型建议、Excel/CSV 导出和 Docker Compose。

## 能做什么

- 解析单个或批量 Wildberries 商品链接/nmId，校验域名并去重。
- 在无真实 Token 时装载 6 个商品、4 个活动、30 天统计与公开观察演示数据。
- 计算 CTR、CPC、CPM、加购率、转化率、CPO、ROAS 与 DRR；缺失或除零返回 `null`。
- 展示仪表盘、活动、搜索簇、商品、竞品活跃度估算、建议和同步状态。
- 保存自有 Seller API Token 的加密引用；只回显掩码状态。
- 调用已由 Wildberries 官方文档确认的只读端点，并处理超时、429、`Retry-After`、退避、响应验证和限流。
- 导出带格式的 9 工作表 Excel 和 UTF-8 CSV。

## 不能做什么

- 不能获得竞品后台真实费用、预算、CPC、出价、ROAS 或账户设置。
- 不绕过登录、验证码、访问限制或反爬机制。
- MVP 不创建/删除/启停广告，不修改出价、预算、关键词或减词。
- 没有真实 Token 时不能完成官方 API 的账户级响应契约验证。

## 两种模式

| 模式 | 数据来源 | 可见指标 | 标签 |
|---|---|---|---|
| 自有商品 | 用户授权的官方 Seller API | 活动、预算、费用、统计、搜索簇、销售漏斗（取决于 Token 类别） | 官方 API 数据 |
| 竞品 | 合法公开页面观察 | 价格、折扣、评价、评论、公开排名、明确推广标记 | 公开观察数据 / 估算 |

`DEMO_MODE=true` 时所有 fixtures 均显示“演示数据”，不会伪装成真实 Wildberries 数据。

## 环境要求

- Python 3.12+（开发时已用 3.14.6 验证）
- Node.js 20.9+（开发时已用 22.22.3 验证）
- npm 10+
- Docker + Docker Compose（容器启动方式）

## 本地启动

### 1. 后端

PowerShell：

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.tasks.seed_demo
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

macOS/Linux 将可执行文件路径替换为 `.venv/bin/...`。

### 2. 前端

```bash
cd frontend
npm ci
npm run dev
```

打开 `http://localhost:3000`。Demo 默认管理员：`admin` / `demo-admin`。只用于本地，部署前必须通过环境变量更换。

API 文档：`http://localhost:8000/docs`；健康检查：`http://localhost:8000/api/v1/system/health`。

## Docker 启动

```bash
cp .env.example .env
# 填写 APP_SECRET_KEY、TOKEN_ENCRYPTION_KEY、ADMIN_PASSWORD
docker compose up --build
```

Compose 启动 PostgreSQL、后端和前端，并为三个服务定义健康检查。首次启动自动执行 Alembic 迁移和幂等 Demo 装载。

## 数据库迁移

```bash
cd backend
alembic upgrade head
alembic revision --autogenerate -m "describe_change"
```

测试/零配置开发默认使用 `backend/wb_ad_intelligence.db`；Docker 使用 PostgreSQL 17。

## 配置真实 WB API Token

推荐从“设置”页保存 Token：后端会使用 `TOKEN_ENCRYPTION_KEY`（或开发环境的应用密钥派生键）加密。也可设置 `WB_API_TOKEN` 供单账户部署使用，但不要提交 `.env`。

Token 类别应匹配接口：推广端点需要 Promotion 类别，销售漏斗需要 Analytics 类别。真实同步已实现活动与 31 天窗口统计的幂等 upsert、修订版本、失败活动隔离和续跑；映射已通过显式 schema 与模拟集成测试，但在真实 Token/响应完成契约捕获前仍标记为“未验证”。

安全验证命令只从本地环境或加密账户读取凭据，不输出完整 Token：

```bash
cd backend
python -m app.tools.validate_wb_credentials
python -m app.tools.capture_wb_contract --endpoint campaign-stats --campaign-id 123456 --date-from 2026-07-01 --date-to 2026-07-07
```

## 添加商品

进入“商品管理”，每行输入一个标准 URL、带查询参数的 URL、移动端 URL 或 nmId，选择“自有商品”或“竞品”。解析器不会跟随短链重定向，也不会对任意 URL 发起请求；无法直接解析的短链应先由用户在浏览器中展开。

## Chrome 浏览器人工采集助手

自动 Playwright 公开采集默认保持 `PUBLIC_COLLECTION_ENABLED=false`。浏览器人工采集由独立的
`BROWSER_OBSERVATION_ENABLED=true` 控制，两者互不影响。扩展源码在
`browser-extension/`，运行 `npm ci && npm run build && npm run package` 后，可加载
`browser-extension/dist/`，安装包生成到
`browser-extension/artifacts/wb-browser-capture-assistant.zip`。

扩展仅在用户点击“读取当前页面”后解析当前已展示的 Wildberries DOM，并在用户再次确认后才把
预览数据发送到 `http://localhost:8000`。它不会自动打开、刷新、搜索、滚动或翻页，也不会读取
Cookie、浏览器存储、账户凭据或 WB Token。保存的数据来源固定为
`manual_browser_capture`，采集器版本为 `chrome-extension-v1`。

## 同步

- Demo：在“同步与系统状态”页运行，幂等装载 fixtures 并保存任务记录。
- 官方：`POST /api/v1/sync`，请求包含 `mode=official` 和 `account_id`。
- 日期窗口工具会按照官方 7/31/365 天限制切片，并在合并时按业务键去重。
- 单活动失败不会阻断其他活动；`POST /api/v1/sync/{job_id}/retry` 只续跑失败活动。

## 导出报告

仪表盘可直接下载 Excel/CSV。也可调用：

```text
GET /api/v1/exports/excel?date_from=2026-06-22&date_to=2026-07-21
GET /api/v1/exports/csv?date_from=2026-06-22&date_to=2026-07-21
```

Excel 包含 Summary、Products、Campaigns、Daily Statistics、Search Clusters、Competitor Observations、Search Positions、Recommendations、Data Quality。

## 测试和质量检查

```powershell
cd backend
.\.venv\Scripts\pytest.exe
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .

cd ..\frontend
npm test -- --run
npm run lint
npm run build
```

后端端到端测试覆盖：输入链接 → 提取 nmId → 创建商品 → Demo 同步 → 指标生成 → 仪表盘响应 → Excel/CSV 导出。

## 常见错误

- `401`：管理员 Token 缺失/过期；重新登录。
- `Token reference cannot be decrypted`：`TOKEN_ENCRYPTION_KEY` 发生变化；恢复原密钥或重新保存 Token。
- `429`：WB 限流；客户端尊重 `Retry-After` 并最多退避重试 3 次。
- “无数据”：字段不适用、Token 类别无权限或官方未返回；不是 0。
- 公开采集失败：系统记录原因并停止，不尝试绕过平台机制。可使用 fixtures 或已有快照。

## 安全注意事项

- 不提交 `.env`、真实 Token、Cookie 或导出中的敏感信息。
- 生产环境使用高熵 `APP_SECRET_KEY`、独立 Fernet `TOKEN_ENCRYPTION_KEY` 和 Secret Manager/KMS。
- Compose 默认凭据只供本地开发；公网部署必须放在 TLS 反向代理和访问控制之后。
- 出站请求限于集中白名单；导出不接受文件路径；ORM 使用参数化查询。
- `WB_API_READ_ONLY=true` 且 `ENABLE_WB_WRITE_ACTIONS=false` 是默认且受配置校验的状态。

更多说明见 `docs/ARCHITECTURE.md`、`docs/DATA_SOURCES.md`、`docs/METRICS.md`、`docs/COMPLIANCE.md`、`docs/API.md`、`docs/USER_GUIDE.md`、`docs/REAL_API_VALIDATION.md`、`docs/BETA_ACCEPTANCE.md` 和 `docs/OPERATIONS.md`。
