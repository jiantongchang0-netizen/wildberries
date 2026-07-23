# 架构说明

查阅日期：2026-07-21。

## 目标与边界

WB Ad Intelligence 是一个可本地运行、Docker 化、默认只读的广告分析与竞品公开监控 MVP。系统明确区分三类数据：

1. `official_api`：用户授权后从 Wildberries 官方 Seller API 获得的自有店铺数据。
2. `public_observation`：无需绕过登录、验证码或访问限制即可看到的公开页面观察。
3. `estimate`：由公开观察样本推导的投放活跃度和策略推测；不是费用、预算、CPC 或 ROAS 事实。

第一版不执行任何广告写操作。写适配器仅保留隔离接口；即使以后实现，也必须同时满足 `ENABLE_WB_WRITE_ACTIONS=true`、只读开关关闭和二次确认。

## 技术选择

- 后端：Python 3.14、FastAPI、Pydantic 2、SQLAlchemy 2.0、Alembic、httpx、tenacity、APScheduler、pandas、openpyxl。
- 前端：Next.js 16 App Router、React 19、TypeScript、Tailwind CSS 4、Recharts。
- 数据：生产/Compose 使用 PostgreSQL；测试和零配置本地开发允许 SQLite，确保无 Token 也能运行 Demo。
- 调度：MVP 使用进程内 APScheduler。部署多副本时必须迁移到独立 worker/队列，避免重复调度。
- 公开采集：`FixturePublicCollector` 默认可用；Playwright 实现由 `PUBLIC_COLLECTION_ENABLED` 显式开启。
- 竞品任务：`CompetitorMonitoringConfig` 保存每商品范围和频率，`CollectionJob` 保存异步状态；单进程执行器串行运行，到期任务由 APScheduler 触发。

没有采用 Sites/D1 作为主存储：需求明确指定 FastAPI、PostgreSQL、Alembic、Docker Compose 和本地部署路径，D1/Worker 会使真实 API 同步、Playwright 和 Python 数据导出拆成另一套运行时。前端仍采用组件化、响应式和可访问性设计规范。

## 模块边界

```text
Browser / Next.js
        |
        v
FastAPI /api/v1
  |-- api            参数、认证、分页、错误映射
  |-- services       业务用例
  |   |-- analytics  纯指标与推荐规则
  |   |-- wildberries 官方 API 适配器与同步
  |   |-- competitor 公开采集与估算
  |   `-- exports    Excel/CSV
  |-- repositories   SQLAlchemy 查询与事务
  |-- models         持久化模型
  `-- tasks          调度入口
        |
        v
PostgreSQL
```

路由不得包含指标公式或第三方响应字段猜测。所有外部响应先由适配器验证，原始载荷保留在 JSON 字段中；Optional 字段缺失时保持 `null`。

## 数据一致性

- `Product.nm_id` 唯一。
- 日统计按 `campaign_id + product_id + stat_date` 唯一。
- 搜索簇统计按 `campaign_id + product_id + cluster_name + stat_date` 唯一。
- 同步采用 upsert，并用官方窗口上限自动切片；切片结果在事务内去重。
- 时间持久化为 UTC；接口输出 ISO 8601；UI 同时显示所选时区。
- 金额使用 `NUMERIC`/Decimal，禁止用二进制浮点作为财务事实。

## 安全

- MVP 管理员认证使用短期 HMAC 签名 Bearer 会话；应用密钥不再返回前端。登录失败按客户端地址做进程内限速。会话存于 sessionStorage，不使用认证 Cookie，因此当前 API 不暴露 Cookie 型 CSRF 面。
- WB Token 只以应用密钥派生的 Fernet 密文保存，API 仅返回掩码。生产建议改为云 Secret Manager/KMS 引用。
- 外部请求只允许集中白名单中的 WB 官方 API 主机和受支持公开域名；链接解析不触发任意 URL 请求，避免 SSRF。
- 日志中对 `Authorization`、Token、Cookie 和密钥递归脱敏。
- 导出在内存生成并返回固定安全文件名，不接受任意路径。
- 请求超时、批量上限、分页上限和响应体上限由配置控制。

## 初始化与增量同步

容器启动入口在 Uvicorn 前执行 Alembic；PostgreSQL advisory lock 防止同一数据库的多实例 migration 竞争。Demo seed 只在 `DEMO_MODE=true` 执行且以业务唯一键幂等。

官方活动统计按最长 31 天切片，并按活动隔离失败。日统计以 `campaign + product + date` upsert；`payload_hash` 相同只更新 `last_seen_at/sync_job_id`，变化时覆盖事实字段并递增 `data_revision`。只有本次所有选中活动均无失败才推进账户成功游标。原始 payload、首次/最后发现时间、同步任务和 schema hash 保留用于审计。

## 可扩展性

第三方 API、公开采集、Repository、指标和导出均以接口隔离。增加新 WB 字段时优先在适配器版本中映射并保留 raw payload；增加新采集方式时不得改变公开数据合规边界。生产扩展路径为：独立 worker、任务队列、对象存储导出、指标物化视图、Secret Manager 和 OpenTelemetry。
