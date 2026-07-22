# 运维手册

最后更新：2026-07-22（Asia/Shanghai）。

## 运行边界

- 真实 WB Token 只放在未提交的本地 `.env`、容器 Secret 或 Secret Manager，不写入命令参数、日志、文档、测试 fixture 或聊天。
- `DEMO_MODE=true` 才允许 `admin / demo-admin`、默认应用密钥派生的 Token 加密和 Demo seed。
- 非 Demo 模式会拒绝：缺失/默认管理员密码、少于 32 字符或默认应用密钥、缺失/无效 Fernet 密钥、Demo PostgreSQL 密码和通配 CORS。
- 官方 API 和公开采集默认只读。`PUBLIC_COLLECTION_ENABLED=false` 应保持默认，除非部署者已确认当地规则和平台条款。

## 首次配置

复制 `.env.example` 为未提交的 `.env`，至少同时替换以下值：

```text
POSTGRES_PASSWORD=<独立强密码>
DATABASE_URL=postgresql+psycopg://wb:<同一 URL 编码密码>@db:5432/wb_ad_intelligence
APP_SECRET_KEY=<至少 32 字符高熵随机值>
TOKEN_ENCRYPTION_KEY=<Fernet key>
ADMIN_PASSWORD=<独立强密码>
DEMO_MODE=true
```

可在本地生成值；输出只复制到 `.env`，不要提交：

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

真实 WB 凭据按类别分别配置：

```text
WB_PROMOTION_API_TOKEN=<Promotion 最小只读 Token>
WB_ANALYTICS_API_TOKEN=<Analytics 最小只读 Token>
```

只有既有部署确实使用统一 Token 时才设置 `WB_API_TOKEN` 兼容项。不要假设 Promotion 与 Analytics 一定共用 Token。

## 启动、健康和停止

```bash
docker compose up --build -d
docker compose ps
docker compose logs --tail 100 backend frontend db
docker compose stop
docker compose start
docker compose down
```

后端容器入口会先执行 `python -m app.tools.initialize`，然后启动 Uvicorn。PostgreSQL 使用 advisory lock 串行 migration；migration 可重复执行。只有 `DEMO_MODE=true` 才执行幂等 seed，非 Demo 不注入演示数据。

健康入口：

- 后端：`http://localhost:8000/api/v1/system/health`
- 前端：`http://localhost:3000`
- 前端到后端代理：`http://localhost:3000/backend-api/system/health`

浏览器始终访问同源 `/backend-api`，容器内由 Next.js 代理到 `http://backend:8000/api/v1`；不要在浏览器配置容器服务名，也不要在容器内使用 `localhost:8000` 指代后端。

## 更新与 migration

更新前先备份，随后获取经过审查的版本并执行：

```bash
docker compose build
docker compose up -d
docker compose ps
```

手动 migration（通常不需要，因为容器入口会自动执行）：

```bash
make migrate
```

查看当前版本：

```bash
cd backend
python -m alembic current
python -m alembic heads
```

不要让多个独立迁移系统同时管理同一数据库。Compose 内置入口已处理同一 PostgreSQL 库上的并发启动锁。

## Demo seed 与模式切换

```bash
make seed-demo
```

seed 重复运行不会产生重复数据。切换真实模式前：

1. 备份数据库。
2. 配置所有非 Demo 必需密钥/密码和明确 CORS 源。
3. 设置 `DEMO_MODE=false`。
4. 保持 `WB_API_READ_ONLY=true`、`ENABLE_WB_WRITE_ACTIONS=false`。
5. 运行 `make doctor`，再启动服务。
6. 运行 `make validate-wb`；真实数据不会自动与 Demo 数据混成真实事实。正式试用建议使用独立空库。

切回 Demo 时使用独立 Demo 数据库/volume，避免混淆数据来源。

## 凭据验证与契约捕获

首次设置本地 Token 时，不要把 Token 放入命令参数或聊天。请从项目根目录运行安全输入脚本；两个提示均使用 `Read-Host -AsSecureString`，只更新被 Git 忽略的 `.env`：

```powershell
scripts\set-wb-tokens.ps1
```

需要撤销本地 Token 时运行 `scripts\clear-wb-tokens.ps1`，它只清空 Promotion 和 Analytics 两个字段。

设置完成后，从 `backend` 目录执行：

```powershell
.\.venv\Scripts\python.exe -m app.tools.validate_wb_credentials `
  --output-dir ..\runtime\validation
```

不得使用不受支持的 `--output <file>`。报告写入 Git 忽略的 `runtime/validation/`，只包含 Token 掩码、HTTP 状态、耗时、权限状态和安全错误类别。

契约捕获示例：

```bash
cd backend
python -m app.tools.capture_wb_contract --endpoint campaign-groups
python -m app.tools.capture_wb_contract --endpoint campaign-stats --campaign-id 123456 --date-from 2026-07-01 --date-to 2026-07-07
python -m app.tools.capture_wb_contract --endpoint daily-search-clusters --campaign-id 123456 --nm-id 987654321 --date-from 2026-07-01 --date-to 2026-07-07
python -m app.tools.capture_wb_contract --endpoint sales-funnel --nm-id 987654321 --date-from 2026-07-01 --date-to 2026-07-07 --anonymous-fixture
python -m app.tools.anonymize_wb_contract var/wb-contracts/<capture>.json
```

真实响应默认写入 `backend/var/wb-contracts/`，不会自动提交。Authorization、Cookie、Seller SID/TIN、账号和联系方式会脱敏；商品、活动和统计业务字段保留供契约验证。

## Token 与加密密钥轮换

WB Token 轮换：在 WB 创建新的最小只读 Token，在设置页新建对应类别账户并点击“验证权限”，完成一次受控同步后撤销旧 Token。不要先撤销仍在使用的 Token。

Fernet 密钥轮换需要短暂停机和数据库备份。保持当前 `TOKEN_ENCRYPTION_KEY` 可用，临时设置新的 `NEW_TOKEN_ENCRYPTION_KEY`，然后：

```bash
cd backend
python -m app.tools.rotate_token_encryption_key
```

命令先解密全部引用，全部成功后才在一个事务中重加密，且不输出 Token。完成后立即把部署的 `TOKEN_ENCRYPTION_KEY` 改为新值、移除 `NEW_TOKEN_ENCRYPTION_KEY` 并重启验证。若中途失败，不要丢弃旧密钥。

## 同步失败、429 与续跑

- `partial_success`：至少一个活动成功、至少一个活动失败；已成功数据保留。
- `failed`：本次没有成功统计记录；旧正确数据不会被空响应或失败覆盖。
- `empty_campaign_ids`：接口成功但返回空数据，不解释为 0。
- 429：客户端尊重 `Retry-After` 并最多重试 3 次；持续限流时停止人工重试，等待官方窗口恢复。

失败任务详情只保存安全错误类别和活动 ID。可通过管理员会话调用：

```text
POST /api/v1/sync/{job_id}/retry
```

续跑只选择原任务的失败活动和原日期窗口。检查 Token 类别、活动状态（统计端点只支持官方规定状态）和日期上限后再重试。

## PostgreSQL 备份与恢复

备份使用自定义格式 `pg_dump -Fc`：

```bash
make backup
```

文件写入 `backups/`。恢复会清理并重建目标库对象，是有破坏性的操作；先核对环境、文件和最近备份，再显式确认：

```bash
CONFIRM_RESTORE=YES make restore BACKUP_FILE=../backups/wb-ad-intelligence-YYYYMMDDTHHMMSSZ.dump
```

Windows PowerShell 可先执行 `$env:CONFIRM_RESTORE='YES'` 再运行 Make。恢复后依次执行 migration、`make doctor`、后端健康检查和只读抽样核对。不要在未确认目标数据库时恢复。

## 导出与旧文件清理

API 导出必须持有有效管理员 Bearer 会话，服务端不接受文件路径。直接数据库导出：

```bash
make export
```

仅清理仓库 `outputs/` 中已经确认不再需要的 `.xlsx/.csv`。PowerShell 示例：

```powershell
Get-ChildItem -LiteralPath .\outputs -File -Include *.xlsx,*.csv |
  Where-Object LastWriteTime -lt (Get-Date).AddDays(-30) |
  Remove-Item
```

执行前先不带 `Remove-Item` 查看准确列表；不要对仓库根目录做递归删除。

## 日志与公开采集

```bash
docker compose logs -f --tail 200 backend
docker compose logs -f --tail 200 frontend
docker compose logs -f --tail 200 db
```

日志不得出现 Authorization、Cookie、密码、完整 Token 或响应原文。请求日志只记录 request ID、端点名、HTTP 状态、耗时和尝试次数。

禁用公开采集：

```text
PUBLIC_COLLECTION_ENABLED=false
```

采集器使用全新匿名浏览上下文，不登录、不隐藏自动化、不调用内部接口、不处理 CAPTCHA。检测到 CAPTCHA/访问限制立即记录 `blocked` 并停止；低频率、串行和缓存仅用于降低请求压力。失败截图和 HTML 文本摘要写入 Git 忽略的 `backend/var/collector-failures/`，不保存 Cookie 或输入值。

## 诊断与完整 Docker 烟雾测试

```bash
make doctor
make test
make lint
make docker-smoke
```

Windows 可覆盖解释器：

```powershell
make doctor PYTHON=.venv/Scripts/python.exe NPM=npm.cmd
```

`make doctor` 只报告环境变量名称是否配置，不输出值。`make docker-smoke` 使用唯一 `wb-beta-smoke-*` Compose project、独立空 volume 和端口 18000/13000，实际检查 config、build、自动 migration/seed、健康、前端代理、登录、Excel/CSV 权限导出、重启、停止/启动和数据持久化；结束时只删除该临时 project 的 volume。

当前开发机器没有 Docker CLI，因此本轮没有执行 Compose 烟雾测试；相关结果必须保持“未验证”。
