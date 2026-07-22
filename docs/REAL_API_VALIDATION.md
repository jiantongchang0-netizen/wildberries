# 真实 WB API 验证记录

最后更新：2026-07-22（Asia/Shanghai）

## 结论

当前真实 WB API 状态：**BLOCKED**。本地非 Demo `.env` 和安全边界已经配置并通过静态运行校验，但 Promotion/Analytics Token 仍为空；Windows 正等待 WSL 功能启用后的重启，Docker/PostgreSQL 尚未部署。本轮没有调用凭据验证工具或任何 WB API，不得用 Demo、Mock 或自动测试替代真实账户响应。

官方契约核对来源：

- https://dev.wildberries.ru/en/docs/openapi/api-information
- https://dev.wildberries.ru/en/docs/openapi/promotion
- https://dev.wildberries.ru/en/docs/openapi/analytics

上述文档在 2026-07-21 核对；最终 Optional 规则、金额/税口径、空响应、分页和活动差异仍必须以获授权店铺的脱敏真实响应为准。

## 实际执行记录

| 日期 | 命令/检查 | 实际结果 |
|---|---|---|
| 2026-07-22 | Docker CLI 预检 | `docker` 不在 PATH，三个标准安装路径均不存在；预检包装器退出码 20；`docker version`、Compose 和 daemon 检查无法执行 |
| 2026-07-22 | 根目录 `.env`/进程环境检查 | 仓库未发现 `.env`；Promotion、Analytics、`DEMO_MODE`、`PUBLIC_COLLECTION_ENABLED` 均为 `not_configured`，未显示任何值 |
| 2026-07-22 | `python -m app.tools.doctor --no-http` | 退出码 0，但实际为 Demo/defaults/Demo-derived key；SQLite migration `0002` 可达，不满足本轮非 Demo 前置条件 |
| 2026-07-22 | `git status --short` | 退出码 128；`.git` 不是有效 Git 元数据 |
| 2026-07-22 | 备份目录检查 | `backups/` 不存在，未创建或删除文件 |
| 2026-07-22 | 只读敏感信息扫描 | PASS；未发现私钥/JWT 强特征或仓库 `.env` |
| 2026-07-22 | 外部 API、契约、同步、核对 | 预检失败后停止；全部 `NOT TESTED`，数据库未修改 |
| 2026-07-22 | Git 三项诊断 | 三个命令均退出 128；`.git` 是包含 0 个条目的空目录；`ALLOW_GIT_INIT` 未配置，未删除或初始化 |
| 2026-07-22 | 生产环境字段诊断 | `.env` 缺失；运行时生产字段均为 `missing`，生产安全状态 `invalid`；只输出分类，未输出值 |
| 2026-07-22 | 本地环境模板 | 创建 `.env.local.template`，仅含占位符、安全只读开关和操作员输入字段；没有生成或写入真实随机密钥 |
| 2026-07-22 | 运行目录与忽略规则 | 创建并验证 `backups/`、`runtime/validation/`、`runtime/contracts/`、`runtime/exports/` 可写；`.gitignore` 包含 `.env`、`runtime/`、`backups/` |
| 2026-07-22 | Docker 三项检测 | CLI 仍缺失，检测包装器退出 40；未执行 Compose 或真实 API 验收 |
| 2026-07-22 | Windows 管理员预检 | Windows 10 专业版 19045 x64；固件虚拟化/SLAT 已启用，内存 15.92 GB |
| 2026-07-22 | WSL 功能启用与复检 | Virtual Machine Platform 与 WSL 均为 `Enabled`；`wsl --version` 退出 0；`pending_reboot=true` |
| 2026-07-22 | 重启检查点 | 保存 `runtime/validation/resume-state.json`，创建 `scripts/resume-beta-validation.ps1`；未继续 Docker 或 WB API |
| 2026-07-21 | `python -m pytest -q`（修改前） | 28 passed |
| 2026-07-21 | `python -m pytest -q`（本轮最终全量） | 40 passed |
| 2026-07-21 | `ruff check .` / `ruff format --check .` | 通过 |
| 2026-07-21 | `npm.cmd test -- --run` | 4 passed |
| 2026-07-21 | `npm.cmd run lint` / `npm.cmd run build` | 通过；14 个 App Router 路由生成 |
| 2026-07-21 | 全新 Demo SQLite 执行 `python -m app.tools.initialize` 两次 | 第一次 120 条日报，第二次 0；最终 6 商品/120 日报/1 Demo 初始化任务，Alembic `0002` |
| 2026-07-21 | 现有 SQLite `0001 -> 0002` 后再执行 upgrade | 两次均成功；120 条日报保留，审计时间无 null；升级前备份在 Git 忽略目录 |
| 2026-07-21 | 全新 `DEMO_MODE=false` SQLite 初始化两次 | 两次 seed 均为 0；最终商品 0、账户 0、Alembic `0002` |
| 2026-07-21 | 本地 FastAPI + Next.js 真实进程烟雾测试 | 前端代理/数据库 healthy；签名会话 28800 秒；30 天仪表盘、数据质量、11 项核对通过 |
| 2026-07-21 | 未认证/认证 CSV、Excel 导出 | 未认证 401；认证 CSV 13992 bytes、Excel 57973 bytes |
| 2026-07-21 | `python -m app.tools.validate_wb_credentials` | 安全报告已写入 Git 忽略目录；三个类别均 `not_configured`，退出码 2，无 Token 输出 |
| 2026-07-21 | `python -m app.tools.capture_wb_contract --endpoint campaign-groups` | 因未配置 Promotion Token 安全停止，退出码 2；未伪造响应样本 |
| 2026-07-21 | `python -m app.tools.docker_smoke` | Docker CLI 不可用，退出码 1；Compose 实机步骤未运行 |
| 2026-07-21 | Git status | `.git` 目录不是有效 Git 元数据，`git status` 退出码 128；未擅自初始化仓库 |
| 2026-07-21 | 私钥/JWT/.env/硬编码 Authorization 扫描 | 未发现匹配项；扫描排除依赖、构建产物和 Git 忽略的本地验证目录 |

本地进程首次尝试用 PowerShell `Start-Process` 时因环境同时存在 `Path/PATH` 键而在启动前失败；改为规范化环境键的受控 Python 子进程后通过。全新 SQLite 首次初始化也曾因目标父目录不存在而失败；初始化器现会先安全创建 SQLite 父目录，随后重复验证通过。这两项失败均未被隐藏。

## 凭据验证结果

实际生成的安全报告核心结果：

```json
{
  "promotion_access": false,
  "analytics_access": false,
  "account_access": false,
  "rate_limit_detected": false,
  "tested_endpoints": [
    {"endpoint": "promotion_ping", "status": "not_configured"},
    {"endpoint": "analytics_ping", "status": "not_configured"},
    {"endpoint": "seller_info", "status": "not_configured"}
  ]
}
```

这表示“未配置”，不是“Token 无效”或“权限不足”。工具分别区分 401、403、404、429、timeout、连接失败和 schema 异常；HTTP 错误响应也可脱敏捕获，不会为了通过 schema 而退化为核心 `dict[str, Any]`。

## 已实现、待真实确认的显式契约

| API 类别 | 端点用途 | 显式核心 schema | 真实 HTTP / schema hash |
|---|---|---|---|
| Account | Seller info | seller name/SID/TIN/trademark；捕获时账户字段脱敏 | 未执行 / 未生成 |
| Promotion | Ping | `TS`、`Status` | 未执行 / 未生成 |
| Promotion | 活动分组 | type/status/count/advertId/changeTime/all | 未执行 / 未生成 |
| Promotion | 活动详情 | id/status/bid type/settings/nm settings/timestamps | 未执行 / 未生成 |
| Promotion | fullstats | advertId/day/app/nmId/views/clicks/sum/atbs/orders/sum_price | 未执行 / 未生成 |
| Promotion | 余额/预算 | balance/net/bonus/cash/netting/total | 未执行 / 未生成 |
| Promotion | 每日搜索簇 | advertId/nmId/date/normQuery/views/clicks/spend/orders 等 Optional 字段 | 未执行 / 未生成 |
| Analytics | 销售漏斗/逐日漏斗 | product nmId、selected/history、订单/金额/货币核心字段 | 未执行 / 未生成 |

未知额外字段由 Pydantic `extra=allow` 保留供脱敏契约捕获，但核心标识和业务层级必须通过显式模型验证。

## 增量同步的非真实验证

自动集成测试已覆盖：首次 7 天、相同窗口重复、扩展 30 天、当天、空响应、缺失字段、同日修订、活动状态变化、单活动失败隔离和只续跑失败活动。原有客户端测试覆盖 429/`Retry-After`；新增测试覆盖 timeout 与 401/403/404/429 分类。

这些测试证明本地幂等和错误语义，但**不能证明真实 WB payload 已匹配**。真实 7 天同步、重复同步和指标核对仍为未验证。

## 仍不确定的字段与口径

- `fullstats` 在目标店铺活动类型中的商品层级、空列表、缺失字段和当日回补形态。
- 金额按官方语义和系统配置暂以 RUB 显示；`spend` 是否含税保持 `unknown`。
- 事件日期的官方时区、店铺时区和 `source_updated_at`；官方未返回来源更新时间时字段保持 null。
- 每日搜索簇在 CPM/CPC 活动中的 Optional 差异、空响应和可能的结构变化。
- 广告归因订单/收入与 Analytics 全部订单/购买金额的归因窗口差异。
- Seller Portal UI 的舍入方式。核对页面不把 null 当 0，也不平均日比率。

## 真实 Token 检查点

不要把 Token 发到聊天。请只在本机仓库根目录未提交的 `.env` 中配置：

```text
WB_PROMOTION_API_TOKEN=<可撤销的 Promotion 类最小只读 Token>
WB_ANALYTICS_API_TOKEN=<可撤销的 Analytics 类最小只读 Token>
```

最小权限和样本要求：

- Promotion Token：允许 `ping`、seller info、活动列表/详情和活动统计只读；若验证搜索簇/资金显示，再增加相应只读访问，不授予创建、充值、启停、改价、改出价或关键词写权限。
- Analytics Token：允许 Analytics `ping` 和销售漏斗只读；与 Promotion Token 独立配置。
- nmId：一个当前属于本店、确实在所选活动内并在验证期有统计的自有商品；不要使用竞品 nmId。
- 活动 ID：需要。选择状态为官方 fullstats 支持的 7、9 或 11，优先一个近期有曝光/点击的活动。
- 稳定 7 天窗口：建议 `2026-07-12` 至 `2026-07-18`；先同步一次，再重复同一窗口。
- 30 天扩展窗口：建议 `2026-06-19` 至 `2026-07-18`。
- 当日修订检查：单独验证 `2026-07-21`，并明确当日数据可能延迟回补。

配置后先运行：

```bash
cd backend
python -m app.tools.validate_wb_credentials
```

确认安全报告后再按 `docs/OPERATIONS.md` 捕获契约和执行受控同步。所有报告和原始样本默认进入 Git 忽略目录，不自动提交。
