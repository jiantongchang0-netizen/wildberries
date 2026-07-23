# Beta 外部环境验收记录

验证日期：2026-07-22

验证时区：Asia/Shanghai（Windows `China Standard Time`）

验证环境：Windows 10 Professional 10.0.19045 x64、WSL 2.7.10、Docker Desktop 4.83.0

验收分支：`chore/beta-environment-validation`

状态只使用：`PASS`、`FAIL`、`BLOCKED`、`NOT TESTED`。

## Beta 总结论

**BLOCKED**

Docker、PostgreSQL、非 Demo 安全配置、本地导出、备份恢复和完整代码回归均已实机通过。Promotion/Analytics Token、自有 nmId 和活动 ID 尚未配置，因此没有调用任何真实 WB API；真实契约、真实同步和指标核对不能标记为 PASS。

## 验收矩阵

| # | 验收项 | 状态 | 本轮实际证据 |
|---:|---|---|---|
| 1 | Git 仓库与验收分支 | PASS | 有效工作树；分支 `chore/beta-environment-validation`；基线提交存在；`.env`、`runtime/`、`backups/` 均未被跟踪或暂存 |
| 2 | 本地非 Demo 配置 | PASS | `.env` 存在并被忽略；`DEMO_MODE=false`、`WB_API_READ_ONLY=true`、`ENABLE_WB_WRITE_ACTIONS=false`、`PUBLIC_COLLECTION_ENABLED=false`；Fernet、应用密钥及非默认管理员均通过 doctor；未记录值 |
| 3 | Docker CLI 与 daemon | PASS | Client/Server `29.6.2`；Compose `5.3.1`；`docker info` 成功；`docker run --rm hello-world` 退出 0 |
| 4 | Docker 程序和数据迁移至 E 盘 | PASS | Docker Desktop 位于 `E:\Docker\Desktop`；WSL 数据盘位于 `E:\Docker\Data\disk\docker_data.vhdx`；原 C 盘程序目录与原 C 盘 VHD 不存在；安装器固定兼容目录 `C:\Program Files\Docker\cli-plugins` 仍保留 |
| 5 | Compose 配置与镜像构建 | PASS | `docker compose config` 成功；最终镜像实际生成并运行；运行容器 image ID 与 `latest` 一致；最终 Docker smoke 退出 0 |
| 6 | PostgreSQL 与 migration | PASS | PostgreSQL healthy；Alembic 自动迁移为 `0002`；system identifier 为 `7665229179146293282` |
| 7 | Backend、Frontend 与容器网络 | PASS | Backend、Frontend healthy；Backend、OpenAPI、Frontend、Frontend 代理均 HTTP 200；代理使用容器服务名而非错误的 `localhost` |
| 8 | 非 Demo 初始化 | PASS | `products=0`、`advertising_campaigns=0`、`campaign_daily_stats=0`；未注入 6 商品、4 活动或 120 条 Demo 日报 |
| 9 | 重启与持久化 | PASS | 最终镜像执行 `docker compose restart` 退出 0；三服务恢复 healthy；PostgreSQL system identifier 和业务行数前后相同；此前整套 Desktop 重启与 stop/start 也已实测 |
| 10 | PostgreSQL 备份和隔离恢复 | PASS | 备份退出 0，43,019 bytes；恢复到独立 `wb-beta-restore` 项目退出 0；Alembic `0002` 和关键表可查询；临时容器、卷、网络均清理为 0，生产库未覆盖 |
| 11 | doctor | PASS | 宿主 Node/Python + 临时无卷数据库端口代理运行；非 Demo、Fernet、数据库/迁移、Backend、Frontend 全部 OK；退出 0；WB 凭据仅 WARN；代理已删除 |
| 12 | 后端回归 | PASS | Ruff format：68 files；Ruff check 通过；pytest：42 passed |
| 13 | 前端回归 | PASS | `npm ci` 退出 0（499 packages）；Vitest：2 files / 4 tests passed；ESLint 通过；Next.js 生产构建通过，14 个静态路由生成；npm audit 报告 8 个依赖漏洞，未执行破坏性的 force 升级 |
| 14 | Docker smoke | PASS | 全新临时卷、健康检查、代理、Excel/CSV、restart、stop/start、持久化全部通过；临时资源已清理 |
| 15 | 登录与生产安全边界 | PASS | 默认 `admin/demo-admin` 返回 401；本地配置管理员返回 200；非 Demo 缺少/默认安全值与写开关边界由回归测试覆盖；实际运行禁写、禁公开采集 |
| 16 | 本地数据质量和导出 | PASS | 非 Demo 数据质量 API 实际返回 `unknown`、31 issues、30 anomalies；Excel Data Quality 含 31 条真实扫描明细；Excel/CSV 实际生成到 gitignored `runtime/` |
| 17 | Excel 标签与版式 | PASS | Summary、Daily Statistics、Data Quality 均冻结 `A2`、启用筛选、表头换行、A 列宽 12；来源标签区分 Demo、官方 API、公开观察、估算和真实混合 |
| 18 | 敏感信息扫描 | PASS | 实际密钥值在 Git 与容器日志匹配数均为 0；私钥/JWT/日志 Authorization 匹配数均为 0；敏感运行文件跟踪/暂存数均为 0 |
| 19 | Promotion Token 权限 | BLOCKED | `WB_PROMOTION_API_TOKEN=not_configured`；未发请求，不能解释为 unauthorized/forbidden |
| 20 | Analytics Token 权限 | BLOCKED | `WB_ANALYTICS_API_TOKEN=not_configured`；未发请求，不能解释为 unauthorized/forbidden |
| 21 | 自有 nmId 与活动 ID | BLOCKED | 两个验证输入均 `not_configured`；店铺时区已配置但不足以启动外部验收 |
| 22 | 真实只读契约捕获 | NOT TESTED | Token 和业务标识缺失；未调用活动、统计、搜索簇、销售漏斗或余额接口 |
| 23 | 真实 7 天增量/重复/扩展同步 | NOT TESTED | 未调用真实 WB API；自动化契约与幂等测试不能冒充真实结果 |
| 24 | 真实指标核对 | NOT TESTED | 没有官方真实 7 天原始值，未生成真实 `metric-reconciliation.xlsx` |
| 25 | 真实数据质量核对 | NOT TESTED | 本地扫描器已实测，但没有真实 WB 同步数据可扫描 |

## 关键命令与退出结果

| 命令/检查 | 退出结果 | 状态 |
|---|---:|---|
| `docker version` / `docker compose version` / `docker info` | 0 / 0 / 0 | PASS |
| `docker run --rm hello-world` | 0 | PASS |
| `docker compose up -d` / `docker compose ps` | 0 / 0 | PASS |
| `python -m app.tools.docker_smoke` | 0 | PASS |
| 最终 `docker compose restart` | 0 | PASS |
| doctor（生产配置、PostgreSQL、HTTP） | 0 | PASS |
| `ruff format --check .` / `ruff check .` | 0 / 0 | PASS |
| `pytest -q` | 0，42 passed | PASS |
| `npm.cmd ci` / `test -- --run` / `lint` / `build` | 0 / 0 / 0 / 0 | PASS |
| PostgreSQL backup / isolated restore | 0 / 0 | PASS |
| WB 权限、契约、同步、指标 | 未执行 | BLOCKED / NOT TESTED |

## 可审计文件

- `runtime/validation/data-quality.json`（Git ignored）
- `runtime/exports/wb-ad-intelligence.xlsx`（Git ignored）
- `runtime/exports/wb-ad-intelligence.csv`（Git ignored）
- `backups/wb-ad-intelligence-20260722T100246Z.dump`（Git ignored）
- `docs/REAL_API_VALIDATION.md`
- `outputs/IMPLEMENTATION_SUMMARY.md`
