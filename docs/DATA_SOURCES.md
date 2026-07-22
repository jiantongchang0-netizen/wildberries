# 数据源登记

查阅日期：2026-07-21。只登记 Wildberries 官方开发者门户已确认的接口。接口仍可能变更，运行时适配器必须验证响应结构并保留原始载荷。

## 官方 Seller API（自有商品）

| 用途 | 方法与 URL | 官方限制/注意事项 | MVP 状态 |
|---|---|---|---|
| API/Token 连通性 | `GET https://advert-api.wildberries.ru/ping` | 每个主机 30 秒最多 3 次；不是服务可用性探针 | 已确认，待真实 Token 验证 |
| 卖家账户访问 | `GET https://common-api.wildberries.ru/api/v1/seller-info` | 任意类别非测试 Token；1 req/min；账号标识不写入验证报告 | 已确认，待真实 Token 验证 |
| 活动分组列表 | `GET https://advert-api.wildberries.ru/adv/v1/promotion/count` | 个人/服务 Token：5 req/s，200 ms 间隔，burst 5；基础 Token 更低 | 已确认只读 |
| 活动详情 | `GET https://advert-api.wildberries.ru/api/advert/v2/adverts` | 最多 50 个 ID；个人/服务 Token：5 req/s | 已确认只读 |
| 活动预算 | `GET https://advert-api.wildberries.ru/adv/v1/budget?id=...` | 4 req/s，250 ms 间隔，burst 4 | 已确认只读 |
| 账户余额 | `GET https://advert-api.wildberries.ru/adv/v1/balance` | 个人/服务 Token：1 req/s | 已确认只读 |
| 实际费用历史 | `GET https://advert-api.wildberries.ru/adv/v1/upd?from=...&to=...` | 日期窗口 1–31 天；1 req/s | 已确认只读 |
| 活动统计 | `GET https://advert-api.wildberries.ru/adv/v3/fullstats` | 单次最多 31 天；仅状态 7/9/11；个人/服务 Token 每分钟 3 次、20 秒间隔 | 已确认只读 |
| 搜索簇统计 | `POST https://advert-api.wildberries.ru/adv/v0/normquery/stats` | 文档标注 CPM；按方法限流 | 已确认只读 |
| 每日搜索簇统计 | `POST https://advert-api.wildberries.ru/adv/v1/normquery/stats` | 支持 CPM 与 CPC；CPC 响应不提供 views/CTR/CPM | 已确认只读 |
| 商品销售漏斗 | `POST https://seller-analytics-api.wildberries.ru/api/analytics/v3/sales-funnel/products` | Analytics 类 Token；最长回溯 365 天，数据通常每小时更新 | 已确认只读 |
| 商品逐日漏斗 | `POST https://seller-analytics-api.wildberries.ru/api/analytics/v3/sales-funnel/products/history` | 单次最多最近一周 | 已确认只读 |

官方来源：

- https://dev.wildberries.ru/en/docs/openapi/promotion
- https://dev.wildberries.ru/en/docs/openapi/analytics
- https://dev.wildberries.ru/en/docs/openapi/api-information
- https://dev.wildberries.ru/en/release-notes
- https://dev.wildberries.ru/en/sandbox

2026-04-02 官方变更日志说明：`/adv/v0/normquery/stats` 与 `/adv/v1/normquery/stats` 已支持 CPC 活动，但 CPC 不提供 `views`、`ctr`、`cpm`。因此模型中这些字段必须是 Optional，UI 显示“无数据”，不能写 0。

## 未接入或禁止

- `adv/v2/fullstats` 已被官方标记 Deprecated，MVP 不接入。
- 创建/删除/启动/暂停活动、修改出价、充值、修改关键词/减词全部禁止。
- 未在官方开发者门户确认的内部接口不调用。
- 未经真实 Token 的响应契约、权限类别和账户差异尚未验证，不声明为已完成事实。

## 公开观察（竞品）

来源仅限无需绕过访问控制即可看到的 `wildberries.ru` 商品和搜索页面。可保存标题、品牌、卖家、价格、折扣、评分、评论数、公开促销标签、公开可售/配送信息、公开标注推广位置和证据摘要。

限制：页面结构、区域、时间、登录状态和个性化会影响结果。采集失败时记录原因并指数退避，降级为 fixtures、人工导入或已有快照分析；不得绕过验证码、登录、限流或反爬机制。

## Fixtures

fixtures 是确定性的演示/测试数据，来源标记为 `demo`。它不代表真实店铺、费用或排名，不得与官方数据混合显示为事实。
