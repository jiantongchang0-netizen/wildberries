# Beta 外部环境验收记录

验证日期：2026-07-22

时区：Asia/Shanghai

验证环境：Windows / Codex 当前进程 / 仓库 `files-mentioned-by-the-user-wildberries`

状态只使用：`PASS`、`FAIL`、`BLOCKED`、`NOT TESTED`。

## 总结论

**BLOCKED**

Git、`.env` 和 Docker 检查点尚未解除。按照验收规则，本轮未执行 Compose、真实 WB API、真实同步、指标核对或回归测试，也未修改数据库。

## 验收矩阵

| # | 验收项 | 状态 | 本轮实际证据 |
|---:|---|---|---|
| 1 | Git 工作树有效 | FAIL | `git rev-parse --show-toplevel`、`git rev-parse --is-inside-work-tree`、`git status` 均退出 128；`.git` 存在但为空目录；`ALLOW_GIT_INIT` 未配置，未删除或初始化 `.git` |
| 2 | 根目录 `.env` 存在且生产字段已填写 | BLOCKED | `.env` 缺失；所有运行时生产字段均为 `missing`，未读取或输出任何密钥值 |
| 3 | 无密钥本地初始化模板 | PASS | 已创建 `.env.local.template`；只包含占位符和安全开关，不包含随机密钥或 Token |
| 4 | `backups/` 与 `runtime/` 运行目录 | PASS | `backups/`、`runtime/validation/`、`runtime/contracts/`、`runtime/exports/` 已创建并完成临时写入/删除探针 |
| 5 | 敏感运行目录被 Git 忽略 | PASS | `.gitignore` 明确包含 `.env`、`runtime/`、`backups/` |
| 6 | 非 Demo 安全配置 | BLOCKED | `.env` 缺失；`DEMO_MODE`、应用密钥、Fernet 密钥、管理员凭据、数据库凭据及店铺时区均未形成有效运行配置 |
| 7 | 只读与公开采集安全开关 | BLOCKED | 模板固定 `ENABLE_WB_WRITE_ACTIONS=false`、`WB_API_READ_ONLY=true`、`PUBLIC_COLLECTION_ENABLED=false`，但实际 `.env` 尚未创建，故未做运行时验收 |
| 8 | Docker CLI 与 daemon | BLOCKED | `docker` 不在 PATH，Docker Desktop、ProgramData、Rancher Desktop 标准路径均无 CLI；`docker version`、`docker compose version`、`docker info` 无法执行，检测包装器退出 40 |
| 9 | Docker Compose/PostgreSQL 实机验收 | NOT TESTED | Docker 检查点失败；未执行 `down -v`、build、up、ps、logs 或 restart |
| 10 | Promotion/Analytics/Account 权限 | NOT TESTED | Docker、非 Demo 安全和 Token 前置条件未满足；未调用凭据工具或任何 WB 端点 |
| 11 | 真实契约、同步、指标、数据质量 | NOT TESTED | 未调用外部 API，未生成真实 runtime 报告，数据库未修改 |
| 12 | 本轮回归、Docker smoke、导出、备份恢复 | NOT TESTED | 规则要求环境阻塞解除后才执行；历史测试结果未计入本轮 |

## 人工解除阻塞检查点

1. 安装并启动 Docker Desktop 或兼容 Docker 环境，确保新终端中的 `docker version`、`docker compose version` 和 `docker info` 均成功。
2. 从 `.env.local.template` 本地复制为 `.env`，填写数据库密码、至少 32 字符的随机应用密钥、有效 Fernet 密钥、非默认管理员凭据、Promotion/Analytics 最小只读 Token、自有 nmId、只读活动 ID 和 IANA 店铺时区；不得把 `.env` 或值发送到聊天。
3. 恢复有效 Git 元数据，或仅在明确设置 `ALLOW_GIT_INIT=true` 后另行授权初始化；当前空 `.git` 未被修改。
