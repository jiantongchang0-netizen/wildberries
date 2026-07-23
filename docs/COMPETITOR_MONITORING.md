# 竞品公开监控

## 数据边界

竞品模式只处理普通未登录访客可见的公开字段：商品标题、品牌、卖家、价格、折扣、评分、评论数、可售状态、公开促销标签，以及指定地区和关键词下的公开搜索位置。系统不登录竞品账户，不获取或推断竞品后台费用、预算、出价、CPC、ROAS、账户设置或受限接口数据。

`PUBLIC_COLLECTION_ENABLED=false` 是安全默认值。关闭时可以保存监控设置和查看已有记录，但 `POST /competitors/{product_id}/collect` 返回 `403`，调度器也不会访问 Wildberries。

## 配置与频率

每个 `competitor` 商品有一条 `CompetitorMonitoringConfig`：

- `region`：观察地区。
- `keywords`：去空白并按大小写去重，最多 20 个。
- `collection_frequency`：`manual`、`daily`、`twice_daily` 或 `weekly`。
- `max_search_pages`：默认 1，最多由 `COMPETITOR_MAX_SEARCH_PAGES` 控制（MVP 默认 3）。
- `collect_product_page`、`collect_search_position`：采集范围开关。
- `save_evidence`：成功任务是否保存精简 JSON 证据。
- `consecutive_failures`、`auto_paused`：连续失败与自动暂停状态。

应用内 APScheduler 每分钟检查一次到期配置，实际频率最高每天两次。MVP 使用单并发执行器；多副本生产部署必须改用带分布式锁的独立队列和 worker。

## 任务状态

手动采集先创建 `CollectionJob` 并返回 `202` 和任务 ID，页面轮询任务状态：

- `queued` / `running`：排队或执行中。
- `success`：所有启用目标成功。
- `partial_success`：至少一个目标成功，另一个目标失败。
- `failed`：超时、页面结构变化、无采集目标或其他失败。
- `blocked`：验证码、访问限制或 HTTP 拒绝；采集立即停止。
- `cancelled`：保留给后续队列实现。

同一竞品已有 `queued`/`running` 任务时，新请求返回 `409`。失败后按指数间隔退避；连续失败达到 `COMPETITOR_FAILURE_PAUSE_THRESHOLD`（默认 5）后自动暂停。用户检查原因并重新启用配置时清零暂停状态。

## 快照、排名与内容版本

商品公开字段排序序列化后计算 SHA-256 `payload_hash`。同一商品内容未变化时不新增内容版本，只更新 `last_seen_at`；变化时创建新的 `ProductSnapshot`。原始证据只保留必要的公开来源摘要。

每个关键词每次采集创建一条 `SearchPositionObservation`。未在配置页数内找到商品时状态为 `not_found`，不是位置 0。无法可靠判断公开推广标识时 `sponsored_detected=null`，不得把未知值显示成“未投放”。

公开搜索结果受地区、时间、未登录状态、个性化和页面实验影响，因此排名只能作为观察样本，不是稳定平台报表。

## 活跃度估算

活跃度使用公开推广出现频率、关键词覆盖、位置稳定性、时间覆盖、排名、价格和内容变化计算 0–100 分。只有至少 3 条有效公开观察并覆盖至少 2 个不同时间点才返回分数；否则 `score=null` 并给出明确的样本说明。

该分数始终是 `estimate`，不能换算成竞品真实费用、预算、出价、CPC 或 ROAS，也不能用于财务核算。

## 证据与保留

失败证据写入 `runtime/competitor-evidence`：任务 JSON 只含错误类型、选择器版本和公开来源摘要；Playwright 遇到受限或结构异常时可保存有界截图和最多 20,000 字符的精简 HTML 摘要。文件按 `COMPETITOR_EVIDENCE_RETENTION_DAYS`（默认 14 天）清理，不保存 Cookie、登录态或验证码解答。

## 受控验证

先用不会联网的预览确认选择范围：

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.tasks.collect_competitors --due-only --dry-run
```

只有代码、Fixture 测试和本地安全配置都通过后，才可由用户在本地显式设置 `PUBLIC_COLLECTION_ENABLED=true`，并仅用一个竞品、一个关键词、一页、低频率执行验证。遇到验证码或访问限制立即停止，不绕过平台机制。
