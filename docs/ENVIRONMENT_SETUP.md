# 外部环境准备记录

最后更新：2026-07-22（Asia/Shanghai）

## 当前环境

| 项目 | 状态 | 实际结果 |
|---|---|---|
| Git 验收分支 | PASS | `chore/beta-environment-validation`，起点 `c19c781b7540f6f5852216f6f0625d4b8334e47d` |
| Windows | PASS | Windows 10 专业版 10.0.19045，64 位 |
| 硬件虚拟化 | PASS | 固件虚拟化和 SLAT 已启用 |
| 管理员预检 | PASS | 提升权限预检成功 |
| Virtual Machine Platform | PASS | 已通过官方 DISM 启用；管理员复检为 `Enabled` |
| Windows Subsystem for Linux | PASS | 已通过官方 DISM 启用；管理员复检为 `Enabled` |
| WSL 2 | BLOCKED | `wsl --version` 已退出 0，但 Windows 标记需要重启后才能完成可用性验收 |
| Docker Desktop | BLOCKED | Docker CLI 尚不存在 |
| 磁盘 | PASS | 项目卷总计 80 GB，功能启用后剩余 10.47 GB |
| 内存 | PASS | 15.92 GB |

详细的非敏感机器记录位于 Git 忽略文件 `runtime/validation/environment-preflight.json` 和 `runtime/validation/windows-admin-preflight.json`。

WSL 功能启用命令首次包装进程退出 1，因为旧 WSL 在功能切换过程中未完成 `--install`；随后提升权限复检确认两个必需功能均为 `Enabled`、`wsl --version` 退出 0，并确认 `pending_reboot=true`。没有把首次包装错误冒充成功。

## 安全边界

- `.env`、`runtime/`、`backups/`、`work/` 均由 Git 忽略。
- `.env` 中非 Demo 密钥和管理员凭据已配置，但不会写入本文或日志。
- `DEMO_MODE=false`、`WB_API_READ_ONLY=true`、`ENABLE_WB_WRITE_ACTIONS=false`、`PUBLIC_COLLECTION_ENABLED=false`。
- Promotion 与 Analytics Token 保持为空，Docker/PostgreSQL 本地验收完成前不调用 WB API。

## 重启续跑

若 Windows 功能启用后要求重启，请在重启后从项目根目录运行：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\resume-beta-validation.ps1
```

脚本只使用官方 `winget` 包 `Docker.DockerDesktop`，启动标准路径中的 Docker Desktop，最多等待 5 分钟，并以 `docker version`、`docker compose version`、`docker info` 和 `hello-world` 为验收依据。
