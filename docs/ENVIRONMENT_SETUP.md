# 外部环境准备与 Docker E 盘部署记录

最后更新：2026-07-22（Asia/Shanghai）

## 环境清单

| 项目 | 状态 | 实际结果 |
|---|---|---|
| Windows | PASS | Windows 10 Professional 10.0.19045 x64 |
| PowerShell | PASS | 5.1.19041.6456 |
| WSL 2 | PASS | WSL 2.7.10；默认发行版 `docker-desktop`，版本 2 |
| Python | PASS | 3.14.6 |
| Node/npm | PASS | Node 22.22.3；npm 10.9.8 |
| Git | PASS | 2.55.0.windows.3；有效验收分支 |
| Docker | PASS | Desktop 4.83.0；Client/Server 29.6.2；Compose 5.3.1 |
| Docker daemon | PASS | `docker info` 和 `hello-world` 均成功 |
| PostgreSQL | PASS | healthy；Alembic `0002` |

## E 盘布局

- Docker Desktop 主程序：`E:\Docker\Desktop`
- Docker WSL 数据盘：`E:\Docker\Data\disk\docker_data.vhdx`
- 迁移前 VHD 备份：`E:\Docker\MigrationBackup\docker_data.pre-move.vhdx`
- 迁移前逻辑备份：`E:\Docker\MigrationBackup\wb-ad-intelligence-20260722T070215Z.dump`

迁移时源 VHD 与备份 SHA-256 均为 `369fbde5e67d01029f45e04abdc8942c212ba1c6b04f08729c85ce285d674644`。恢复后的活动数据盘会随 Docker 使用继续增长，因此最终文件大小不再与迁移前静态备份相同。

原 `C:\Program Files\Docker\Docker` 和原用户目录 Docker VHD 均不存在。Docker Desktop 安装器仍在 `C:\Program Files\Docker\cli-plugins` 保存固定兼容插件副本；未用非标准 junction 替换它。

最终磁盘检查：C 盘约 8.68 GB 可用，E 盘约 4.89 GB 可用。E 盘还保留迁移前 VHD、安装器和一个新建空数据盘备份；清理前必须逐一确认文件用途，不得删除活动数据盘或唯一备份。

## 运行安全配置

- `.env`、`runtime/`、`backups/` 均被 Git 忽略。
- `.env` 中只记录本地生成的高熵安全值；文档、日志和测试不保存值。
- `DEMO_MODE=false`
- `WB_API_READ_ONLY=true`
- `ENABLE_WB_WRITE_ACTIONS=false`
- `PUBLIC_COLLECTION_ENABLED=false`
- Promotion 与 Analytics Token 当前为空。

## 启动与验收

当前机器实际使用：

```powershell
$env:Path = "E:\Docker\Desktop\resources\bin;$env:Path"
docker version
docker compose version
docker info
docker compose up -d
docker compose ps
```

健康端点：

- Backend：`http://localhost:8000/api/v1/system/health`
- OpenAPI：`http://localhost:8000/openapi.json`
- Frontend：`http://localhost:3000`
- Frontend proxy：`http://localhost:3000/backend-api/system/health`

四项在最终 restart 后均为 HTTP 200。PostgreSQL system identifier 与关键业务表行数在 restart 前后相同。

## 重启续跑脚本

`scripts/resume-beta-validation.ps1` 同时识别 E 盘当前安装路径和标准 C 盘路径，检查 daemon、Compose 和 hello-world。脚本不会写入 WB Token。

## WB 安全输入

本地环境全部通过后，使用 `scripts/set-wb-tokens.ps1` 的 SecureString 提示写入两个只读 Token；使用 `scripts/clear-wb-tokens.ps1` 只清除这两个字段。两个脚本均不显示完整 Token，也不修改其他 `.env` 设置。
