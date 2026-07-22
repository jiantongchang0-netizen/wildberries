# WB Ad Intelligence — 真实环境验收与接口契约交付摘要

日期：2026-07-22（Asia/Shanghai）

## 结论

外部环境 Beta 验收在预检阶段被阻塞，Beta 总结论为 **BLOCKED**。2026-07-22 的当前执行环境没有 Docker CLI，仓库中没有 `.env`，Promotion/Analytics Token 和非 Demo 开关均为 `not_configured`。因此 PostgreSQL 容器实机流程、真实 WB 契约、真实活动同步、指标核对及本轮完整回归均为 `NOT TESTED`；没有使用 Demo、Mock 或 2026-07-21 的自动测试冒充本轮真实结果。

## 2026-07-22 外部环境预检

- Docker：BLOCKED。`docker` 不在 PATH，Docker Desktop、ProgramData 和 Rancher Desktop 标准路径也没有 CLI；最新检测包装器退出码 40，三个 Docker 命令无法执行。
- `.env`：BLOCKED。仓库范围未发现 `.env`；运行时生产字段均为 `missing`，没有输出值。已提供无密钥 `.env.local.template`。
- 非 Demo 安全：BLOCKED。实际运行配置仍为 Demo/defaults；模板保留严格的只读、禁写和禁公开采集开关，但必须由用户本地填写密钥与凭据后才能验收。
- 运行目录：PASS。`backups/`、`runtime/validation/`、`runtime/contracts/`、`runtime/exports/` 已创建并验证可写；均受 `.gitignore` 保护。
- Git：FAIL。三个 Git 诊断命令均退出 128；`.git` 是空目录，且 `ALLOW_GIT_INIT` 未配置，因此未删除或初始化。
- 敏感信息扫描：PASS。未发现私钥/JWT 强特征或仓库 `.env`。
- 安全停止：未执行 `docker compose down -v`，未启动容器，未调用 WB API，未修改数据库，未生成真实运行时报告。

## 本轮完成

- Compose 启动链路改为 Alembic migration 后按 `DEMO_MODE` 条件 seed；加入依赖健康检查、前端容器内代理、独立端口和受控 Docker smoke 工具。
- 非 Demo 启动拒绝 Demo 管理员密码、弱应用密钥、缺失加密密钥和示例 PostgreSQL 凭据；登录改为有时效的 HMAC 签名 Bearer 会话并加入限速。
- Promotion、Analytics、Account 三类权限可独立验证并安全持久化；报告只含 Token 掩码和错误分类，不输出凭据。
- 为账户、活动、预算/余额、费用、fullstats、搜索簇和销售漏斗建立显式 Pydantic 契约；保留额外字段用于脱敏捕获，同时要求核心业务标识通过验证。
- 新增脱敏响应捕获、schema hash 和匿名 fixture 工具；HTTP 错误响应也可按失败契约安全留证。
- 实现带游标、日期切片、payload hash、revision、审计时间、任务 ID 和单活动失败隔离的幂等增量同步及失败任务重试。
- 数据质量检查覆盖日期缺口、重复、负值、漏斗倒挂、时区、同步陈旧、schema 变化和采集失败；指标核对保留平台值、本地值、差异、币种、税口径与归因说明，`null` 不伪装为 0。
- 新增数据质量页面、账户权限状态和验证操作；Demo/官方数据及估算值均有显式标识。
- 公开 Playwright 采集器默认关闭，只读取公开页面；遇 CAPTCHA/限制立即停止并保存最小化证据，不登录、不隐身、不绕过限制。
- 补齐初始化、诊断、导出、备份/恢复、Token 加密密钥轮换、Docker smoke、Makefile 和运维手册。

## 2026-07-21 既有本地自动验证结果（非本轮外部验收）

- 后端最终回归：`40 passed`；Ruff check 与 format check 通过。仅有上游 Starlette/httpx 和 Python 3.14 asyncio 弃用警告。
- 前端最终回归：`4 passed`；ESLint 通过；Next.js 16.2.10 生产构建通过，14 个静态页面生成完成。
- 新 Demo SQLite 连续初始化：第一次写入 120 条日报，第二次 0 条；最终 6 商品、120 日报、1 个 Demo 初始化任务，Alembic `0002`。
- 现有 SQLite 从 `0001` 升到 `0002` 后再次升级成功；120 条日报保留，新增审计时间无空值，升级前备份已写入 Git 忽略目录。
- 新非 Demo SQLite 连续初始化两次：两次均不 seed；最终 0 商品、0 账户、Alembic `0002`。
- FastAPI 与 Next.js 受控本地进程 smoke：代理和数据库健康；会话 TTL 28800 秒；应用密钥未返回；30 天仪表盘、数据质量、11 项核对、认证边界与两类导出通过。
- 未认证导出返回 401；认证 CSV 13992 bytes、Excel 57973 bytes。用户可用样本已保存到 `outputs/`。
- WB 凭据验证工具实际执行：Promotion、Analytics、Account 均为 `not_configured`，退出码 2，未发起外部请求、未输出 Token。
- WB 契约捕获工具实际执行：因无 Promotion Token 安全停止，退出码 2，未生成伪造响应。
- Docker smoke 工具实际执行：本机没有 Docker CLI，退出码 1；未宣称 Compose/PostgreSQL 实机通过。
- 敏感信息扫描未发现私钥、JWT、`.env` 或硬编码 Authorization。仓库的 `.git` 目录不是有效 Git 元数据，`git status` 退出码 128；未擅自初始化仓库。

## 已知修复过程

- 新 SQLite 首次初始化曾因目标父目录不存在而失败；初始化器现会安全创建该目录，随后空库、旧库与重复执行验证均通过。
- 本地进程 smoke 首次用 PowerShell `Start-Process` 时因环境中同时存在 `Path/PATH` 而在启动前失败；改用规范化环境键的受控子进程后完整通过。
- 最终回归曾发现一个测试文件导入顺序不符合 Ruff；已修正并重新运行检查与 40 个后端测试，全部通过。

## Beta 阻塞项

1. 真实 Docker Compose 与 PostgreSQL migration、重启、持久化、备份/恢复尚未实机验证。
2. Promotion 和 Analytics 最小只读 Token 尚未配置，真实权限与错误响应未验证。
3. 缺少一个当前自有、在目标活动中有统计的 nmId 和一个 fullstats 支持状态的活动 ID。
4. 真实 7 天、相同窗口重复、30 天扩展和当日修订同步尚未执行。
5. 真实响应 schema hash、金额/税/时区/归因窗口以及平台指标核对尚未完成。
6. 公开页面采集器的真实页面字段仍需在合法、允许访问的环境验证。

详见 `docs/REAL_API_VALIDATION.md`、`docs/BETA_ACCEPTANCE.md` 和 `docs/OPERATIONS.md`。所有未实测项均保持“未验证”。

## 下一检查点需要的本机配置

不要在聊天中发送 Token。只需在仓库根目录未提交的 `.env` 中配置：

```text
WB_PROMOTION_API_TOKEN=<可撤销的 Promotion 最小只读 Token>
WB_ANALYTICS_API_TOKEN=<可撤销的 Analytics 最小只读 Token>
```

并准备：一个自有 nmId、一个近期有统计且状态为 7/9/11 的活动 ID、店铺时区，以及建议窗口 `2026-07-12` 至 `2026-07-18`（7 天）、`2026-06-19` 至 `2026-07-18`（30 天）和 `2026-07-21`（当日修订）。
