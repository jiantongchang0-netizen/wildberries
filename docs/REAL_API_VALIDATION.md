# 真实 WB API 验证记录

最后更新：2026-07-22（Asia/Shanghai）

## 结论

**BLOCKED**

本地 Docker/PostgreSQL 和非 Demo 安全前置条件已经通过，但 Promotion Token、Analytics Token、自有 nmId 和活动 ID 都未配置。本轮没有向 WB 发出请求，没有调用写接口，也没有用 Mock、Demo 或自动化测试冒充真实 API 结果。

## 外部验证状态

| 验证项 | 状态 | 实际结果 |
|---|---|---|
| Promotion Token configured/access | BLOCKED | `not_configured`；未运行真实凭据请求 |
| Analytics Token configured/access | BLOCKED | `not_configured`；未运行真实凭据请求 |
| Account/通用只读权限 | NOT TESTED | 没有可用 Token |
| 活动列表契约 | NOT TESTED | 未发请求 |
| 指定活动统计契约 | NOT TESTED | 活动 ID 与 Token 缺失 |
| 每日搜索簇契约 | NOT TESTED | nmId、活动 ID 与 Token 缺失 |
| 销售漏斗契约 | NOT TESTED | nmId 与 Analytics Token 缺失 |
| 预算/余额只读契约 | NOT TESTED | Promotion Token 缺失 |
| 最近 7 个完整日期同步 | NOT TESTED | 没有真实授权输入 |
| 相同范围重复同步 | NOT TESTED | 首次真实同步未执行 |
| 扩展范围与 data_revision | NOT TESTED | 首次真实同步未执行 |
| 指标核对 | NOT TESTED | 没有官方真实原始值 |
| 真实数据质量扫描 | NOT TESTED | 没有真实 WB 同步数据 |

`not_configured` 不是 `unauthorized`、`forbidden`、`rate_limited`、`timeout` 或 `schema_error`。没有 HTTP 响应时不得伪造状态码。

## 已完成的本地前置验收

| 检查 | 状态 | 证据 |
|---|---|---|
| Docker/PostgreSQL | PASS | 三服务 healthy，PostgreSQL `0002`，Backend/Frontend 200 |
| 非 Demo 安全配置 | PASS | doctor 退出 0；默认管理员 401；写操作与公开采集关闭 |
| 数据持久化 | PASS | restart 前后 system identifier 与业务计数相同 |
| 备份恢复 | PASS | 独立临时项目恢复成功，未覆盖生产库 |
| 本地数据质量 | PASS | 实际扫描 31 issues / 30 anomalies；Excel 写入扫描明细 |
| 敏感信息扫描 | PASS | Git、日志与运行文件未发现实际秘密值 |

## 待捕获的最小真实只读契约

获得最小只读凭据后，仅允许捕获：

1. 活动列表。
2. 指定活动统计。
3. 每日搜索簇。
4. 销售漏斗。
5. 预算或余额读取（权限允许时）。

每个捕获必须写入 Git ignored 的 `runtime/contracts/`，包含捕获时间、端点名、脱敏请求参数、HTTP 状态、耗时、schema hash、脱敏 payload、schema 验证结果、额外/缺失字段及金额/日期单位判断。未知税费、归因窗口或字段含义必须写 `unknown`。

## 安全输入检查点

Token 不得发送到聊天或命令行参数。仓库提供：

```powershell
scripts\set-wb-tokens.ps1
scripts\clear-wb-tokens.ps1
```

输入脚本使用两个 `Read-Host -AsSecureString` 提示，只更新本地 `.env` 中对应字段，保留其他配置，写入前验证 `.env` 被 Git 忽略，控制台只显示 `configured` 和固定掩码。

Token 与业务标识都配置后，从 `backend` 目录使用受支持的命令：

```powershell
.\.venv\Scripts\python.exe -m app.tools.validate_wb_credentials `
  --output-dir ..\runtime\validation
```

不得使用不受支持的 `--output <file>` 参数。权限报告和契约捕获完成后必须再次扫描实际 Token 是否出现在输出中，才允许进入真实同步。

## 真实验收仍需确认的口径

- `spend` 是否含税：`unknown`。
- 广告订单/收入与 Analytics 漏斗的归因窗口：`unknown`。
- 官方事件日期、店铺时区和 `source_updated_at` 的对应关系：待真实响应确认。
- CPM/CPC 活动在搜索簇字段上的 Optional 差异：待真实响应确认。
- Seller Portal 的展示舍入规则：待实际页面核对。
