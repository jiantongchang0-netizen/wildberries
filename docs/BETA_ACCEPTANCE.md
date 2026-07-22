# Beta 外部环境验收记录

验证日期：2026-07-22

时区：Asia/Shanghai

分支：`chore/beta-environment-validation`

状态只使用：`PASS`、`FAIL`、`BLOCKED`、`NOT TESTED`。

## 总结论

**BLOCKED**

Windows 必需功能已经启用，但系统要求重启。Docker、Compose、PostgreSQL、真实 WB API 与本轮完整回归尚未执行。

## 验收矩阵

| # | 验收项 | 状态 | 实际证据 |
|---:|---|---|---|
| 1 | Git 工作树与验收分支 | PASS | 有效仓库；分支 `chore/beta-environment-validation`，起点 `c19c781` |
| 2 | 本地非 Demo `.env` | PASS | `.env` 已配置并被 Git 忽略；非 Demo、Fernet、非默认管理员、禁写与禁公开采集检查通过；未记录敏感值 |
| 3 | Windows/硬件虚拟化 | PASS | Windows 10 专业版 19045 x64；固件虚拟化和 SLAT 已启用 |
| 4 | WSL 与 Virtual Machine Platform 功能 | PASS | 提升权限复检均为 `Enabled`；`wsl --version` 退出 0 |
| 5 | Windows 重启检查点 | BLOCKED | `pending_reboot=true`；已保存 resume state 并创建续跑脚本 |
| 6 | Docker Desktop/daemon | NOT TESTED | 必须在重启后安装和启动 |
| 7 | Compose/PostgreSQL/应用健康 | NOT TESTED | 未构建或启动容器 |
| 8 | 持久化与备份恢复 | NOT TESTED | Docker 未就绪 |
| 9 | 本轮后端/前端完整回归 | NOT TESTED | 规则要求 Docker 正常后执行 |
| 10 | Promotion/Analytics 权限 | NOT TESTED | Token 保持为空，未调用 WB API |
| 11 | 真实契约、同步、指标、数据质量 | NOT TESTED | 未调用外部 API，数据库未写入真实数据 |
| 12 | 最终安全扫描与 Beta 验收 | NOT TESTED | 等待环境与真实只读验收完成 |
