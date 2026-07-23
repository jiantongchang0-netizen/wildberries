# WB 公开页面采集助手

这是一个用户主动触发的 Chrome Manifest V3 扩展。它只在用户打开扩展并点击按钮后，读取当前 Wildberries 页面已经展示的公开信息；不会自动打开、刷新、搜索或翻页。

## 构建

```powershell
cd browser-extension
npm install
npm test
npm run lint
npm run typecheck
npm run build
npm run package
```

构建结果位于 `browser-extension/dist/`。
本项目提交源码、测试和 `package-lock.json`；`dist/` 与 `artifacts/` 默认不提交，
每次由本地或 CI 从源码重新生成。安装包位于
`browser-extension/artifacts/wb-browser-capture-assistant.zip`。

## Chrome 安装

1. 打开 `chrome://extensions`。
2. 开启右上角“开发者模式”。
3. 点击“加载已解压的扩展程序”。
4. 选择本项目的 `browser-extension/dist` 目录。
5. 登录本地 WB Ad Intelligence，进入“设置”。
6. 在“Chrome 浏览器采集助手”区域生成 10 分钟有效的一次性配对码。
7. 打开扩展的“配对设置”，填写设备名称和配对码。

扩展只保存受限设备令牌到 `chrome.storage.local`，不会保存管理员密码。该令牌只能预览和提交公开观察、读取匹配的 competitor 商品；不能访问管理员接口、WB Token 或账户设置。

## 商品页采集

1. 用户自行在正常 Chrome 打开 Wildberries 商品详情页。
2. 用户自行完成平台正常页面检查，确认商品内容已经显示。
3. 点击扩展图标。
4. 点击“读取当前页面”。
5. 检查字段值、来源、置信度和警告，必要时人工编辑。
6. 点击“保存到本地工作台”，再次确认后写入本机。

## 当前搜索页排名

扩展不会打开搜索页或自动翻页。用户需自行打开一个 Wildberries 搜索结果页，然后在扩展中填写关键词、地区、目标 nmId 和当前页码，点击“记录当前搜索结果”。扩展只检查当前已经加载的商品卡片。

无法可靠识别公开推广标识时，`sponsored_detected` 和 `sponsored_position` 都保持 `null`。

## 权限与安全边界

扩展权限只有：

- `activeTab`
- `storage`

主机权限只有：

- `https://www.wildberries.ru/*`
- `http://localhost:8000/*`

扩展不包含远程脚本、CDN、代理配置、验证码处理、指纹伪装或隐身插件；不读取 Cookie、页面存储、请求头、账户凭据或广告后台数据。遇到平台验证或访问限制时，用户必须停止并通过平台正常流程自行处理，扩展不会绕过。
