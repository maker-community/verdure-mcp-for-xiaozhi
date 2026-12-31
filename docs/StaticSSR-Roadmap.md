# 小智 MCP 中转平台 · Blazor Static SSR 重构清单

基线为 [v1.1.4 源码](https://github.com/maker-community/verdure-mcp-for-xiaozhi/tree/1eddbe9)。本文是实施计划，未完成项均以复测和业务验收为准。 当前实现、各页测试证据及尚需在真实环境验证的项目见[逐页验收记录](SSR-Verification.md)。下方旧 Web 目录的源码链接指向基线。

**建议先交付能直接阅读、登录的 SSR 首页。** API 继续托管网站，控制台分批迁移，保留数据库、设备连接、租户归属和小智、涂鸦等已有接入。先在当前 .NET 10 上隔离验证渲染改动，再单独评估与系列网站统一到 .NET 11，避免同时升级协议 SDK、数据库和渲染方式。

## 1. 为什么先改首页

2026-12-31 从同一台电脑使用 Edge、1440 × 900、zh-CN、匿名新上下文、不限速、禁用 Service Worker。按 Navigation Timing 与 Resource Timing 的 transferSize 相加，使用十进制 KB。跨域资源可能不报告字节。实际网络、服务器与内容不同，横向结果只用于判断开销量级。

| 公开首页 | 请求数（含文档） | 传输量 | /_framework/ 请求 | 首次内容绘制 |
|---|---:|---:|---:|---:|
| [小智中转平台](https://hub.verdure-hiro.cn/) | 82 | 3,663 KB | 71 | 2.38 秒 |
| [创客驿站](https://station.verdure-hiro.cn/) | 13 | 205 KB | 0 | 1.42 秒 |
| [绿荫工具桥](https://mcp.verdure-hiro.cn/) | 5 | 50 KB | 0 | 1.36 秒 |

小智取三次完整采样的中位数，另两站各一次。首次绘制包含加载画面。以站名和 `#features` 同时进入 DOM 标记业务首页出现，另检查区块可见。该指标与 LCP、可交互时间分开统计。

| 小智冷启动 | 首字节 | 首次绘制 | 业务首页出现 |
|---|---:|---:|---:|
| 第一次 | 1.29 秒 | 2.64 秒 | 17.55 秒 |
| 第二次 | 0.99 秒 | 2.38 秒 | 9.76 秒 |
| 第三次 | 1.00 秒 | 2.08 秒 | 9.46 秒 |

- `/_framework/` 共 3,463,049 字节，占 94.5%。[前一次优化](https://github.com/maker-community/verdure-mcp-for-xiaozhi/commit/2c23ab5) 已压缩 Logo、二维码，缩小 ICU 并移除外部字体。现有 Logo 约 32 KB。改 SVG 有助于品牌一致性，最大的速度收益来自移除公共页的运行时下载。
- [旧入口](https://github.com/maker-community/verdure-mcp-for-xiaozhi/blob/1eddbe9/src/Verdure.McpPlatform.Web/wwwroot/index.html) 先画加载页、读 localStorage、执行 Blazor.start，再由 [Web 启动代码](https://github.com/maker-community/verdure-mcp-for-xiaozhi/blob/1eddbe9/src/Verdure.McpPlatform.Web/Program.cs) 注册浏览器 OIDC、MudBlazor、HTTP 客户端。[首页组件](https://github.com/maker-community/verdure-mcp-for-xiaozhi/blob/1eddbe9/src/Verdure.McpPlatform.Web/Pages/Index.razor) 主要是文案、图形和按登录态切换的链接，适合直接输出 HTML。
- 首字节仍接近一秒。上线后单独记录反向代理、应用处理和网络耗时。若服务端再次出现 CPU 调度或磁盘阻塞，前端瘦身无法消除这段等待。

## 2. 三个项目如何取舍

| 来源 | 可复用做法 | 这里需要调整的地方 |
|---|---|---|
| [创客驿站 App](https://github.com/maker-community/verdure-maker-station/blob/main/Web/Components/App.razor) 与 [Identity](https://github.com/maker-community/verdure-maker-station/blob/main/Web/Infrastructure/Identity.cs) | 请求阶段读取主题与语言，公共页直接渲染，上传与本地时间脚本按路径加载，Cookie + OIDC，持久化 Data Protection | 驿站启动代码仍注册交互能力与 Mud 服务。只借用页面分层、表单、安全和资源加载方式。本站新 UI 用原生 HTML、CSS 和小型脚本 |
| [工具桥迁移说明](https://github.com/maker-community/verdure-mcp/blob/f33a8a0/docs/StaticSSR.md) 与 [Website.cs](https://github.com/maker-community/verdure-mcp/blob/f33a8a0/src/Verdure.Mcp.Server/Extensions/Website.cs) | Server 承载 Razor 类库，网站独立 Cookie，按端点选择认证，公共布局与控制台分开，共用顶栏、主题、页脚。参考 [冷启动](https://github.com/maker-community/verdure-mcp/blob/f33a8a0/tests/cold_start.py) 和 [浏览器回归](https://github.com/maker-community/verdure-mcp/blob/f33a8a0/tests/website.py) | 中转平台 API 现有 JWT 和 AdminOnly 策略必须保留。工具桥的 API 密钥认证、Hangfire、生图额度和空库上线流程不迁入 |
| [中转平台 API](../src/Verdure.McpPlatform.Api/Program.cs) 与 [服务注册](../src/Verdure.McpPlatform.Api/Extensions/Extensions.cs) | 已有单镜像、同源托管、业务服务、Redis 分布式锁、连接状态、McpSessionManager、ConnectionMonitorHostedService | 网页只读连接状态或提交操作。设备连接归后台服务管理。刷新、退出、关闭浏览器不应主动断开设备，也不需要给普通页面维持 Blazor Circuit |

当前有 16 个页面文件、19 个路由模板，38 个 Razor 文件包含 Mud 组件引用。主风险集中在认证切换、租户隔离和绑定向导。以下按建议 PR 顺序执行，每一阶段可独立验收。

## 3. 分批实施

### P0 · 建立可回退基线

- [ ] 保存当前镜像摘要、站点配置结构、两套回调路径、19 个路由、匿名与登录态截图。仅在隔离 PostgreSQL、Identity 数据库、Redis、Keycloak 和模拟设备上写入测试数据。禁止测试进程拿正式连接或启动第二个生产连接监控器。
- [x] 固定 `local-packages` 中定制 MCP SDK 版本。现有 ApplyDatabaseMigrations 实际对两个上下文调用 EnsureCreatedAsync。首轮不更改库结构，不清空连接或服务绑定，不把现有库直接切换到新的迁移历史。
- [ ] 留下 API 契约快照，覆盖 /api/users、/api/xiaozhi-mcp-endpoints、/api/mcp-services、/api/mcp-bindings、/api/version 和 /api/health。记录正常、401、403、越权及资源不存在时的输出。

### P1 · SSR 首页、Logo 和共用外观

- [x] 在 API 新增服务端 Razor 入口，使用 AddRazorComponents 和 MapRazorComponents。过渡期让精确路径 `/` 返回 SSR，保留旧前端静态文件和其余页面的 SPA 回退。不要在同一程序集重复注册首页。旧控制台可继续用原登录入口。
- [ ] 过渡期 WASM 的登录状态不能直接通过服务器读取。Cookie 接通前首页使用统一的“进入控制台”链接，目标页处理登录。验证从旧 SPA 返回首页会发起完整导航。首页不加载 WASM、MudBlazor、远程字体、认证脚本、二维码，也不等待数据库、Redis 或远端 MCP。
- [x] 保留顺序：产品介绍、特性、支持的连接、架构、社区、接入步骤。保留 `#features`、`#supported-connections`、`#architecture`、`#community`。首屏用一个 h1、简短价值说明、登录或控制台主入口和 GitHub 次入口。公开首页隐藏管理菜单。
- [x] **Logo 提案**：沿用两个系列站的橙色 `#ff611d` 和圆角几何轮廓。以一个中心节点连接左右两端，构成抽象 V，表达“一个连接接入多个工具”。保留英文 Verdure MCP Platform，中文副标题暂用“小智 MCP 中转平台”。确保和创客驿站的 M、工具桥的拱桥图形可区分。
- [x] 交付原创 `brand/mark.svg`、favicon、浅深背景单色版。检查 16/24/40/96 px 识别度。替换 Index、LandingLayout、MainLayout、NavMenu、Footer、旧加载页和 README 的图标引用。文字与图标分离，指定图片宽高，装饰图标用空 alt。首屏背景优先 CSS，必要时提供响应式 WebP。
- [ ] 同步中文和英文资源。顶栏统一语言切换、跟随系统/浅色/深色和账号菜单。偏好通过受防伪保护的 POST 保存到独立 Cookie，首次响应即应用。控制台桌面侧栏、移动抽屉，支持键盘关闭和焦点恢复。页脚只显示一个应用版本，不为版本另发请求。

### P2 · 服务端登录与权限

- [ ] 在 API 端为网站增加独立 Cookie 与 OIDC 授权码流程，校验回跳本地路径、代理 HTTPS 和退出回调。为新旧登录配置互不冲突的回调地址，先并行登记，再切流。浏览器现有令牌不会自动成为新 Cookie，允许用户重新完成 SSO。
- [x] [认证策略](../src/Verdure.McpPlatform.Api/Extensions/AuthenticationExtensions.cs) 按端点区分网站及 JWT API。网站未登录跳转，已登录未授权显示 403。仅凭网站 Cookie 不能调用受保护的 Bearer API。不要让控制台页面改写 /api 下的错误响应。
- [x] 保留 [身份映射](../src/Verdure.McpPlatform.Api/Services/IdentityService.cs) 的 NameIdentifier/sub 兼容性。把 [登录后的用户同步](https://github.com/maker-community/verdure-mcp-for-xiaozhi/blob/1eddbe9/src/Verdure.McpPlatform.Web/Pages/Authentication.razor) 移到服务端，复用 IUserSyncService，验证重复登录不创建新账号，旧连接与绑定仍归原用户。校验客户端角色和 realm 角色，覆盖 User、Admin、无角色及角色被撤销。
- [ ] Cookie 名与其他站隔离，HttpOnly、Secure，按环境配置 SameSite，持久化独立 Data Protection 密钥。评估 offline_access 的必要性。禁止将上游令牌、私有服务认证参数或设备密钥放入页面源码、URL、日志、隐藏字段或客户端存储。个人页面禁止共享缓存。
- [ ] 迁移 /login、/logout 和 /authentication/{action}。保留必要的旧链接兼容处理，退出使用防伪 POST。SSO、用户同步、回调错误、超时和登录后深链接恢复通过后，再切换首页按钮。

### P3 · 控制台和表单

- [x] 新页面直接调用 scoped 应用服务，必要时在 Contracts 或 Application 暴露接口，避免 Web 反向依赖 Api。把原 Minimal API 中的所有权、角色、校验逻辑提取为 API 和页面共用的服务。用户标识从服务端身份取得，禁止信任表单中的租户标识。
- [x] 查询使用 GET 和可分享的分页筛选参数。修改用命名表单或专门 POST 端点，启用防伪校验，成功后重定向，处理重复提交、取消和验证错误。静态页面的按钮不能只靠 @onclick。对话框用原生 dialog，按需加载增强脚本。

| 路由 | 改造与专项验收 |
|---|---|
| /dashboard | [现状](https://github.com/maker-community/verdure-mcp-for-xiaozhi/blob/1eddbe9/src/Verdure.McpPlatform.Web/Pages/Dashboard.razor) 先拉取所有连接及绑定再统计。改为按用户聚合数量和最近几条记录，不加载认证字段。区分空数据和查询失败 |
| /connections、/connections/create、/connections/edit/{Id} | 复用现有分页，取消 [首次渲染后读取窗口宽度](https://github.com/maker-community/verdure-mcp-for-xiaozhi/blob/1eddbe9/src/Verdure.McpPlatform.Web/Pages/Connections.razor) 的 eval，用 CSS 自适应。验证小智、涂鸦、启停、编辑、删除和刷新后状态。状态按需轮询，隐藏页停止请求 |
| /mcp-services、/mcp-services/{Id}、/mcp-services/create、/mcp-services/edit/{Id} | 保留我的服务与公开服务分页。公开目录仍遵守现有登录要求。覆盖 API Key、Basic、Bearer、OAuth2、工具列表和同步。编辑时旧密钥不回显，空值保留，清除要明确确认 |
| /service-bindings、/connections/{ConnectionId}/service-bindings | [原实现](https://github.com/maker-community/verdure-mcp-for-xiaozhi/blob/1eddbe9/src/Verdure.McpPlatform.Web/Pages/ServiceBindings.razor) 会在浏览器展开全部连接的绑定。改为按用户和连接在数据库分页。启用、禁用、删除后返回原筛选页 |
| /service-bindings/create、/service-bindings/edit/{Id} | [创建向导](https://github.com/maker-community/verdure-mcp-for-xiaozhi/blob/1eddbe9/src/Verdure.McpPlatform.Web/Pages/ServiceBindingCreate.razor) 单独拆分。普通入口选择连接、服务、工具，来自公开服务入口跳过服务选择。每步复核资源权限，最后提交重新验证工具集合。测试上一步、刷新、重复提交、跨账号替换 ID、服务被撤回和工具列表过期 |
| /admin/mcp-services、/settings | 管理操作统一执行 AdminOnly，验证公开与私有切换、单个及批量工具同步。普通账号不能伪造请求。个人设置只展示允许的字段，不直接枚举原始 claims |
| /support | 保留登录限制，收款码按点击懒加载，单个弹窗内切换，关闭后恢复焦点。测试不触发付款 |

### P4 · 去除旧壳、交付和回滚

- [x] 全路由通过后，将 Web 收敛到 Razor 类库，合并临时首页入口。删除浏览器端 Program、旧 index、WebAssembly.Authentication、MudBlazor、旧客户端处理器及 SPA 回退。保留外部 API 契约、静态资源和真实 404。核对 AppHost 与解决方案引用。
- [x] 更新 [单镜像构建](../docker/Dockerfile.single-image) 和 [入口脚本](../docker/entrypoint.sh)，移除对 wwwroot/appsettings.json 的运行时重压缩及挂载。保留 5241 和 /api/health。检查最终镜像不含客户端密钥、本地配置、旧缓存或 WASM 运行时。CSS、SVG 使用带版本的静态缓存，验证压缩和代理转发。
- [x] 发布前用模拟设备核验 WebSocket 心跳、断网重连、Redis 锁释放、SSE/流式 HTTP 工具调用。确认两个浏览器同时操作不会创建重复中转会话。旧新实例不能同时争抢真实连接。
- [ ] 先隔离环境验收，再逐步切换。若出现持续登录循环、跨租户泄露、设备掉线或重复执行，停止新实例并回退旧镜像及回调配置。验证旧登录、连接恢复、工具调用与绑定数量。不得重置数据库。
- [x] 更新中英文 README、agents.md、部署文档及截图。移除旧回调前保留回滚窗口。运行时大版本、MCP SDK、数据库结构和 K3s 迁移各自独立评审。

## 4. 验收清单

下列是建议目标，尚未在新版测得。每轮记录提交号、镜像、网络条件和原始样本。

- [x] 匿名首页无需 JS 即可读到标题、正文、导航和登录链接。保留英文产品名与 features 锚点供前后对照。无框架启动下载、无全屏加载动画、无默认 Blazor 长连接。首屏整页静置后传输量 ≤ 200 KB，请求 ≤ 12。
- [ ] 同设备、同网络至少各测五次取中位数。公网业务区块出现时间目标 ≤ 2.5 秒，若首字节过慢单独排查服务端。慢网在本地以 150 ms 延迟、128 KB/s 下载复测，目标 ≤ 3.5 秒。另用浏览器 Performance 记录 LCP、布局偏移和长任务，避免只看加载页首次绘制。
- [ ] 覆盖 360、390、768、1024、1440、1920 px，浅色/深色/跟随系统、中英文、键盘操作。检查顶部菜单、表单错误、长 URL、工具名称、表格和弹窗在窄屏无横向溢出。
- [x] 匿名、A 用户、B 用户、管理员各回归主路径。至少完成“登录 → 创建模拟连接 → 配置服务 → 绑定工具 → 调用 → 禁用 → 删除 → 退出”，核对跨租户读写被拒绝，UTC 时间在用户时区正确显示。
- [x] 构建 Release 和真实部署镜像，核对首页不再请求框架文件，旧深链接可直达，未知路径返回 404。全部通过再移除旧版回滚入口。

### 复测命令

使用独立 Python 环境安装 Playwright，并确保本机有 Edge。脚本只对首页做匿名读取，不读取登录会话。移动参数模拟视口，不模拟真实手机 CPU。旧加载页也显示产品名，因此只检查标题会过早结束。

```powershell
python -m pip install playwright
python -X utf8 scripts/measure_home.py https://hub.verdure-hiro.cn/ --runs 5
python -X utf8 scripts/measure_home.py http://localhost:5241/ --runs 5
python -X utf8 scripts/measure_home.py http://localhost:5241/ --mobile --slow --runs 5
```

[测速脚本](../scripts/measure_home.py) 依赖页面保留 #features 和 Verdure MCP Platform。若品牌文字调整，先定义两版都具备的业务标记。脚本输出的是页面资源统计与内容时间，不验证真实设备连通性。
