# REST API

Base URL：`http://localhost:8000/api/v1`。除登录和健康检查外，所有端点要求 `Authorization: Bearer <admin-token>`。错误统一返回：

```json
{"code":"validation_error","message":"输入验证失败","request_id":"...","details":[]}
```

每个响应包含 `X-Request-ID`。完整、可执行的 OpenAPI 文档位于 `/docs` 和 `/openapi.json`。

## 认证

- `POST /auth/login`：本地管理员登录，返回有过期时间的签名 Bearer 会话；失败尝试受限速保护。

## 商品与账户

- `POST /products/parse`：解析最多 100 个 URL/nmId，不写库。
- `POST /products`：批量解析并创建 `own`/`competitor` 商品。
- `GET /products`：分页、类型筛选和白名单字段排序。
- `GET /products/{id}`：商品详情。
- `GET /competitors`：竞品分页别名。
- `POST /accounts`：加密保存 Seller Token。
- `GET /accounts`：仅返回掩码状态。
- `POST /accounts/{id}/validate`：执行最小只读 Promotion、Analytics 和 Seller Account 权限探测并保存状态；不返回 Token。

## 分析与观察

- `GET /stats/dashboard?date_from=&date_to=`：汇总和逐日趋势。
- `GET /data-quality?date_from=&date_to=`：日期缺口、重复、数值逻辑、时区、过期同步、schema 和采集失败检查。
- `GET /stats/reconciliation?date_from=&date_to=`：平台原始字段与本地指标只读核对；未知值保持 `null`。
- `GET /campaigns?status=&payment_model=`：活动筛选。
- `GET /search-clusters?date_from=&date_to=&limit=`：搜索簇统计。
- `GET /recommendations?severity=&confidence=`：规则建议。
- `GET /competitors/{product_id}/activity`：公开投放活跃度估算。
- `GET/PATCH /competitors/{product_id}/monitoring-config`：读取或更新地区、关键词、频率和采集范围；保存设置本身不访问外网。
- `POST /competitors/{product_id}/collect`：创建手动公开采集任务；全局开关关闭时返回 `403`，已有活动任务时返回 `409`。
- `GET /collection-jobs/{job_id}`：读取 `queued/running/success/partial_success/failed/blocked` 状态和安全错误摘要。
- `GET /competitors/{product_id}/collection-status`：组合返回配置、最近任务、快照、排名、活跃度和来源状态。
- `GET /search-observations`：带地区、环境和公开来源标签的排名观察。

## 同步、导出与健康

- `POST /sync`：运行 Demo 或官方只读同步。
- `POST /sync/{job_id}/retry`：按原窗口只续跑失败活动。
- `GET /sync`：最近任务、错误、重试和耗时。
- `GET /exports/excel`、`GET /exports/csv`：日期范围导出；文件名由服务端安全生成。
- `GET /system/health`：数据库、Demo、外部 API 配置和采集器状态。

## 分页和输入限制

默认 `page_size=25`，最大 100。商品批量导入最多 100 条，仪表盘日期范围最大 365 天，导出文件名不能由调用者指定。排序字段采用枚举白名单，避免动态 SQL 注入。
