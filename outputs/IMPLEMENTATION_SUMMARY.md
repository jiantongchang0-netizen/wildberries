# WB Ad Intelligence — Beta 环境验收交付摘要

日期：2026-07-22（Asia/Shanghai）

## 结论

Beta 总结论：**BLOCKED**。

本地环境阻塞已经解除：Docker Desktop 程序和 WSL 数据盘迁移至 E 盘，Docker/Compose/PostgreSQL、非 Demo 安全、迁移、重启持久化、备份恢复、doctor、后端/前端回归、Docker smoke、本地数据质量及 Excel/CSV 导出均实际通过。真实 WB 阶段仍因两个 Token、nmId 和活动 ID 未配置而阻塞。

## 本轮实际修复

- 将 PostgreSQL 健康检查改为 TCP，避免官方镜像临时 Unix socket 在初始化阶段产生假健康。
- 初始化器只对数据库连接类瞬时错误进行有限重试，支持 E 盘较慢 VHD 在 restart 后恢复；不吞掉非连接错误。
- Docker smoke 显式使用自己的 Demo 管理员凭据，避免本地安全 `.env` 污染隔离 smoke 环境。
- Excel 导出将带时区的 datetime 正规化为 openpyxl 支持的无时区单元格值。
- Excel Data Quality 工作表改为实际调用数据质量扫描并写入明细，不再只有静态说明。
- Excel 来源标签严格区分演示数据、官方 API 数据、公开观察数据、估算数据；仅在真实多来源汇总时标记混合数据。
- Summary、Data Quality、Daily Statistics 增加可读列宽、换行、冻结表头和筛选。
- Docker 重启续跑脚本识别当前 E 盘安装位置。
- 增加安全的本地 WB Token 设置/清除脚本；Token 不进入 PowerShell 历史或控制台输出。

## 实际验收结果

| 项目 | 状态 | 结果 |
|---|---|---|
| Docker Desktop/daemon/hello-world | PASS | Client/Server 29.6.2，Compose 5.3.1，hello-world 退出 0 |
| Compose/PostgreSQL | PASS | db/backend/frontend healthy；Alembic `0002` |
| 非 Demo 初始化 | PASS | 商品、活动、日报均 0，无 Demo seed |
| Restart/persistence | PASS | system identifier 与业务计数保持不变，四个 HTTP 探针 200 |
| Docker smoke | PASS | clean volume、health、proxy、exports、restart、stop/start、persistence 均通过 |
| 备份/隔离恢复 | PASS | 43,019-byte dump；临时恢复 `0002`；临时资源清理为 0 |
| Doctor | PASS | 退出 0；仅 WB credentials 为 WARN/not configured |
| 后端 | PASS | Ruff 通过；42 tests passed |
| 前端 | PASS | `npm ci` 退出 0；4 tests passed；Lint 与 14 路由 build 通过 |
| 数据质量/Excel/CSV | PASS | 31 条真实本地扫描问题写入 Excel；三张关键工作表版式验收通过 |
| 认证边界 | PASS | 默认 admin/demo-admin 401；配置管理员 200 |
| 敏感信息扫描 | PASS | Git/日志实际秘密匹配均为 0 |
| Promotion / Analytics 权限 | BLOCKED | Token 均未配置，未发请求 |
| 真实契约、同步、指标核对 | NOT TESTED | 缺少 Token、nmId 和活动 ID |

## Docker E 盘位置

- 程序：`E:\Docker\Desktop`
- WSL 数据：`E:\Docker\Data\disk\docker_data.vhdx`
- 迁移前 VHD 备份：`E:\Docker\MigrationBackup\docker_data.pre-move.vhdx`
- 迁移逻辑备份：`E:\Docker\MigrationBackup\wb-ad-intelligence-20260722T070215Z.dump`

Docker 安装器要求的兼容 CLI 目录 `C:\Program Files\Docker\cli-plugins` 仍存在；这不是 Docker Desktop 主程序目录。E 盘剩余空间在最终检查时约 4.89 GB，进行大规模镜像构建前应留意空间。

## 本地报告路径

- `docs/BETA_ACCEPTANCE.md`
- `docs/REAL_API_VALIDATION.md`
- `docs/ENVIRONMENT_SETUP.md`
- `runtime/validation/data-quality.json`（Git ignored）
- `runtime/exports/wb-ad-intelligence.xlsx`（Git ignored）
- `runtime/exports/wb-ad-intelligence.csv`（Git ignored）
- `backups/wb-ad-intelligence-20260722T100246Z.dump`（Git ignored）

真实 WB 阶段必须等用户在本机安全输入最小只读 Token 后继续，且不得调用任何写接口。

`npm ci` 的审计输出包含 4 moderate、3 high、1 critical 共 8 个依赖漏洞。本轮没有运行可能引入 breaking changes 的 `npm audit fix --force`；这不改变测试和构建的 PASS，但应作为后续依赖维护项单独评估。
