# 绿荫枢纽 · Static SSR 逐页验收

本地基线为 1eddbe9，旧版 API DLL 的 SHA-256 为 `3BAECC4F803676C5A583A2EA69375AE867BE4B74BA6214E98362592B964CBD78`。新版本保持 .NET 10、定制 MCP SDK、数据库结构和外部接口。Web 是 Razor 类库，Api 统一托管页面、表单和外部 JWT API。未操作线上实例。

## 路由核对

使用 Edge、临时 Keycloak 26.7、PostgreSQL 16 双库、Redis 7.4 和模拟设备。17 个站内页面逐一检查 360、390、768、1024、1440、1920 px 的页面宽度，并保存手机、桌面整页截图。另两个入口验证 HTTP 及登录行为。对比 git 中的旧 @page，保留全部 19 个入口，新增 /action-error 和 /session-error。运行后打开 `artifacts/checks/ssr/index.html`。页面宽度断言不覆盖所有控件内部裁切，也不代表所有浏览器及语言的全排列测试。

| 原路由 | 实际检查 |
|---|---|
| / | 关闭 JS 查看正文和特性，中英文、系统、深浅色切换，CSS 指纹、缓存及传输压缩，首页资源预算、插画解码、社区创客驿站链接 |
| /login | OIDC 授权码、登录后仪表盘、匿名用户访问保护页 |
| /authentication/{action} | 旧 login 跳转和 login-failed 错误页，旧回调不兑换浏览器令牌 |
| /logout | 账号菜单和个人中心直接防伪 POST，旧 GET 入口仍要求确认。检查 Keycloak POST、匿名首页和再次登录时的凭据输入框 |
| /dashboard | 用户统计和空状态，重复登录、SSO 及受保护深链接恢复，移动菜单 Esc 焦点恢复，Cookie 调用外部 API 得到 401 |
| /connections | 状态、两份登录上下文重复启用、连续十次断线重连并调用工具、停用、查 Redis 锁、删除 |
| /connections/create | 新建小智和涂鸦记录。涂鸦使用 HTTPS，仅检查配置，不访问厂商 |
| /connections/edit/{Id} | 隐藏带令牌地址、改名、拒绝其他用户 |
| /mcp-services | 私有和公开目录，撤回后再次读取，删除 |
| /mcp-services/create | Bearer、Basic、API Key、OAuth2 录入，流式 HTTP 与 SSE 同步 |
| /mcp-services/{Id} | 列表、同步、UTC 转本地时间，公开视图隐藏端点和凭据 |
| /mcp-services/edit/{Id} | 编辑描述、保留及清除凭据、不回显，非所有者 404 |
| /service-bindings | 停用、激活、删除，其他租户的 active API 不返回当前绑定 |
| /connections/{ConnectionId}/service-bindings | 连接筛选、保存后返回、跨账号 404 |
| /service-bindings/create | 普通向导及公开快捷入口，上一步、刷新、重复提交、伪造设备、过期工具、服务撤回 |
| /service-bindings/edit/{Id} | 工具预选、更新描述、跨用户 404 |
| /admin/mcp-services | 客户端及 realm 角色、撤权后重新登录、管理员单个与批量同步、公开和收回，普通用户读写 403 |
| /settings | 登录态查看账号与偏好，批量同步后返回 |
| /support | 打开前不加载收款码，打开后切换两张图片，Esc 关闭并恢复焦点，没有支付 |

模拟设备实际发送 initialize、ping、tools/list 和 tools/call。只允许选择的 echo 工具，通过两种传输核对返回内容。Basic、API Key 和 OAuth2 使用模拟字段验证配置操作，不代表第三方授权或付费服务验收。重复提交测试覆盖顺序重放和两个浏览器上下文先后启用，不证明多副本并发写入具有数据库唯一约束。

## 菜单与权限复核

登录按钮与首页主按钮沿用工具桥的橙底白字（常态 #d84709，悬停 #ba3800，圆角 24px）。在 360 和 1440 px 下检查浅色与深色的实际渲染值。

使用隔离账号逐项断言桌面侧栏和手机展开菜单，检查设置页的管理员操作、直接请求管理页及伪造表单。首页显示公共导航和支持入口，登录后右上角显示账号摘要、控制台和退出登录。在 360、1024、1440 px 从账号菜单点击控制台，核对跳转和四项统计。模拟数据和示例邮箱仅用于验收。

| 身份 | 控制台 | 服务管理及批量同步 | 直接请求 |
|---|---|---|---|
| 未登录 | 无菜单 | 不显示 | 受保护页面 302，管理 POST 401 |
| 已登录，无业务角色 | 个人菜单 | 不显示 | 管理页和四项管理 POST 均 403 |
| 客户端 User | 个人菜单 | 不显示 | 管理页和四项管理 POST 均 403 |
| 客户端 Admin | 个人菜单和服务管理 | 显示 | 管理页 200，单项和批量同步、公开及撤回成功 |
| Realm Admin，客户端 User | 个人菜单和服务管理 | 显示 | 管理页 200 |
| 移除客户端 Admin 后重新登录 | 个人菜单 | 不显示 | 管理页和四项管理 POST 均 403 |

无业务角色的登录用户沿用旧版 [Authorize] 规则。Realm Admin 沿用现有角色映射。本次没有扩大角色范围。撤权复测使用新会话，现有 Cookie 仍可能保留旧权限直至过期。

| 普通用户 | 管理员 |
|---|---|
| ![普通用户手机菜单](../assets/screenshots/ssr-menu-user.jpg) | ![管理员手机菜单](../assets/screenshots/ssr-menu-admin.jpg) |

### 功能差异与实拍

本次恢复首页及工具桥导航、列表排序和重置、概览快捷操作与最近连接状态、工具搜索及选中计数。编辑已有绑定时锁定设备和服务，并测试服务 ID 篡改返回 404。切换筛选不丢失已勾选工具。

- [服务详情与工具搜索](../assets/screenshots/ssr-service-detail.jpg)
- [编辑绑定与已选数量](../assets/screenshots/ssr-binding-edit.jpg)
- [管理员服务列表](../assets/screenshots/ssr-admin.jpg)

保留的差异包括列表用分页替代加载更多，公开状态管理集中在管理员页面，设置页隐藏原始身份声明。批量同步失败时展示服务名称，隐藏端点和上游原始报错。最近一次结果在当前进程按管理员账号缓存 5 分钟。外部 B 站链接和支持二维码仅检查页面行为，未发起支付。

## 首页冷启动

本机同一浏览器，每组五次，取中位数。手机为 390 px、150 ms 延迟、128 KB/s 下载。传输统计取 Navigation/Resource Timing，正文以产品名与 features 区块出现计时。LCP 和 CLS 观测到网络空闲。

| 条件 | 请求 / 框架请求 | 传输字节 | 正文 ms | LCP ms | CLS | 长任务 |
|---|---:|---:|---:|---:|---:|---:|
| WASM 桌面 | 82 / 71 | 4,604,299 | 1457 | 1488 | 1.001 | 4 |
| SSR 桌面（含插画） | 5 / 0 | 102,676 | 61 | 156 | 0 | 0 |
| WASM 手机慢网 | 82 / 71 | 4,604,299 | 39508 | 39544 | 1.004 | 3 |
| SSR 手机慢网（含插画） | 5 / 0 | 102,676 | 228 | 1140 | 0 | 0 |

## 复测

需要 .NET 10 运行时、支持该解决方案的 SDK、Docker、Edge、Python、Playwright 和 websockets 16。使用全新输出目录，避免上次 WASM 发布留下静态文件。禁止指向已有业务库。旧基线另从 1eddbe9 发布至 artifacts/baseline 后运行 `python -X utf8 tests/website.py --baseline`。

```powershell
dotnet restore Verdure.McpPlatform.slnx --source https://api.nuget.org/v3/index.json --source ./local-packages
dotnet build Verdure.McpPlatform.slnx -c Release --no-restore
dotnet publish src/Verdure.McpPlatform.Api -c Release --no-restore -o artifacts/release
python -X utf8 tests/website.py
python -X utf8 tests/gallery.py
python -X utf8 tests/export_screenshots.py
docker compose -f docker/docker-compose.single-image.yml config -q
docker build -t verdure-hub:ssr-check -f docker/Dockerfile.single-image .
python -X utf8 tests/image_smoke.py
```

单镜像已在隔离 Docker 网络内检查 5241、/api/health、首页、控制台跳转、404、Data Protection 文件以及旧资源清除。插画改版前的镜像配置摘要为 `sha256:83e6dea4676b3c944f48c0fe94c9433004b6fb1981c0e581044f25bc4c950161`。浏览器测试针对本地 Release 发布包。解决方案未包含独立的 ModelScope 兼容测试项目，没有访问真实第三方测试端点。

## 本地预览

发布后运行 `python -X utf8 tests/website.py --preview`，可加 `--preview-port 51722` 指定端口。程序打印回环地址和停止文件路径，两小时后自动清理，创建提示的停止文件可提前结束。预览与自动化回归使用不同临时库，测试密码随机生成。


### 有数据的演示环境

运行 `python -X utf8 tests/website.py --preview --preview-port 51732 --demo`。只在全新的本地测试栈中通过网站表单创建数据。普通用户 alice 和管理员 manager 各有两台模拟设备、四项绑定以及四个自有服务。六项公开服务可跨账号绑定，桌面助手与电子实验室为私有示例。

示例参考 [天气工具案例](SERVICE_BINDING_WIZARD_IMPROVEMENT.md) 和工具桥等既有业务场景。所有工具使用回环地址，不读取生产配置，不实际生图或操作真实设备。签入后从控制台侧栏进入个人信息和支持页。智能家居绑定包含 80 个模拟工具，超过 6 项在对话框内显示搜索和可滚动列表，无脚本时仍可原地展开。测试检查局部滚动、大小写匹配、空结果和清空搜索。演示完成后可在 artifacts/checks/ssr/demo 查看登录态截图。

[个人中心](../assets/screenshots/ssr-settings.jpg) · [支持我](../assets/screenshots/ssr-support.jpg) · [模拟公开目录](../assets/screenshots/ssr-demo-public.jpg) · [80 个已选工具](../assets/screenshots/ssr-demo-selected.jpg) · [移动端](../assets/screenshots/ssr-demo-selected-mobile.jpg)

## 发布前检查及回退

1. 解决 NuGet 审计警告。此次解决方案构建报告 NU1902/3/4，含本机 AppHost 的 Aspire.Dashboard.Sdk.win-x64 13.2.0。在发布目录的 deps.json 里也找到了触发 NU1903 的 Aspire.Hosting 13.2.0、MessagePack 2.5.192、Microsoft.OpenApi 2.0.0、SQLitePCLRaw.lib.e_sqlite3 2.1.11、YamlDotNet 16.3.0。需分别核对传递依赖来源、升级兼容性及运行时使用范围。本轮未做大版本升级。
2. 固定旧镜像摘要，备份原配置、回调白名单和数据库，记录连接及绑定数量。Keycloak 为网站登记精确的 HTTPS /signin-oidc 和 /signout-callback-oidc，保留旧 /authentication/login-callback 和退出回调至回退窗口结束。启用授权码及 PKCE。无需给网站申请 offline_access。机密客户端从 Secret 注入 Oidc__ClientSecret。
3. 设置 Oidc__Authority、Oidc__Realm、Oidc__ClientId、Oidc__RequireHttpsMetadata，确保浏览器与后端可访问同一 issuer。限制 AllowedHosts 和 TrustedProxy，代理覆盖转发头。KeysDirectory 持久化并限制权限。会话最长 30 分钟且不超过令牌期限，角色更改需刷新登录，已签发 Cookie 不实时撤销。
4. 本地回环 HTTP 完成登录，单独模拟 HTTPS 转发验证安全 Cookie。混用本机 HTTP 身份服务与 HTTPS 回调时授权挑战失败，未关闭 PAR。预发需使用真实 HTTPS 代理及身份服务复核授权、退出、超时和深链接，测公网速度。不要把本地结果当作公网指标。
5. 切流前先停旧连接监控器，避免新旧实例同时管理设备。若出现登录循环、越权、设备掉线或重复执行，停止新实例，恢复旧镜像和回调配置。核对登录、设备重连、工具调用以及绑定数量，不清库。尚未执行线上切换或生产回退。

## 线上页面对照

使用浏览器登录旧版后，只读查看以下页面。线上没有保存配置、启停连接、同步工具、变更公开范围或提交绑定。权限与写操作由隔离环境覆盖。

| 页面 | 线上布局和操作 | 绿荫枢纽 SSR |
| --- | --- | --- |
| 首页 | 特性、接入类型、架构、社区、四步接入、分栏页脚 | 保留海报与驿站友链，加入 QQ 展开、源码、步骤说明及页脚导航 |
| 仪表板 | 四项统计、快速操作、最近连接 | 账号全量统计，最近五条单列绑定数量，支持按状态查看 |
| AI 连接 | 搜索排序、卡片、管理入口 | 大屏三列，管理进入设备的绑定列表，启停和编辑直接展示 |
| 连接创建与编辑 | 名称、类型、分类型端点、描述 | 按类型切换，已保存的凭据不回填 |
| MCP 服务 | 我的与公共两个分页签、卡片和操作 | 详情、同步、编辑、删除以及公共服务绑定，服务端分页 |
| 服务创建与编辑 | 基本信息和认证 | 分区显示，修改地址时校验凭据处理方式 |
| 服务详情 | 双栏摘要和工具列表 | 双栏、参数展开、工具过滤，按归属显示同步和编辑 |
| 全部绑定和单设备绑定 | 搜索排序、状态、编辑和停用 | 卡片网格，显示所选工具，可按设备过滤 |
| 新建与编辑绑定 | 线上查看首步选择页及编辑表单 | 连接、服务、工具分步选择，公共服务可直接进入，后续提交仅在本地验证 |
| 管理 MCP 服务 | 搜索、卡片、同步与公开状态 | 管理员专用，服务端再次校验权限 |
| 设置 | 账户信息、声明表、关于、管理员同步 | 个人中心显示名称、邮箱和角色，省略完整声明值，显示版本、项目入口和同步结果 |
| 支持我 | 三个主要入口、二维码弹窗、其他支持方式 | 工具桥双卡布局（B 站关注与充电合并、扫码支持），下方四个入口，单弹窗切换支付方式，分享仅复制首页链接，无法复制时展示链接 |

工具桥式 236px 分组侧栏在 1060px 及以下默认收起，通过顶栏按钮打开。退出位于账号菜单。保留现有主题和 SSR 分页，替代旧版加载更多。演示目录增加离线搜索与黄历模拟，未复制线上用户、端点、密钥或工具调用记录。

## 控制台样式与流程复测

本机 Release 产物通过 tests/website.py 和 tests/website.py --preview --preview-port 51732 --demo。对照 StaticSSR-Roadmap 的主路径，登录、连接及服务表单、绑定工具、调用、停用、删除、退出均已通过。停用后统计从 1/1/1/0 变为 1/1/0/1，重新启用后复原。已启用与未启用卡片分别按状态降序和升序打开全部绑定。管理员同步测试主动模拟 503，预期生成仅管理员可见的失败报告。

七个有数据的后台页面额外检查英文深色和中文跟随系统，六种宽度均无页面横向溢出。首页本机五次中位数为桌面 LCP 196 ms、模拟慢网 LCP 1152 ms，均为 5 个请求、105174 字节、CLS 0。未覆盖真实设备、公网时延、超出 12 项的目录翻页或所有语言及主题排列。

[概览](../assets/screenshots/ssr-demo-dashboard.jpg) · [深色](../assets/screenshots/ssr-demo-dashboard-dark.jpg) · [移动端](../assets/screenshots/ssr-demo-dashboard-mobile.jpg) · [管理](../assets/screenshots/ssr-demo-admin.jpg)

## 单击退出

新登录时在进程内按会话缓存 ID Token，最长 30 分钟且不超过会话期限。Cookie 保存随机引用。退出时移除引用对应的缓存，通过浏览器表单 POST 将 id_token_hint 提交给 Keycloak，不放入 URL。此流程需要允许自动提交表单的脚本。不会保存访问或刷新令牌。旧会话、缓存丢失、进程重启或多副本切换导致缓存未命中时，使用 client_id 回退到 Keycloak 确认页。退出统一登录会影响同一浏览器中的 Keycloak 单点登录。

## 运行中设备的授权边界

小智和涂鸦在 tools/list 与 tools/call 读取当前设备、绑定、服务及工具。连接必须启用，设备与绑定的所有者必须等于当前会话用户，服务必须为本人所有或仍公开，工具必须仍在目录和已选集合中。初始化上游客户端后、发出调用前再次核对权限和配置。数据库查询使用短生命周期作用域，上游网络等待期间不持有数据库连接。数据库不可用时不使用旧配置。

收回共享不删除用户自己的绑定记录，仍可停用或删除。已撤回服务不再出现在其他用户的活跃绑定 API 中，绑定详情、按设备列表和设备内嵌绑定不展示私有服务名称。重新公开后，保留并启用的绑定可重新使用。已发送到外部服务的请求无法被这一检查撤销。

隔离回归使用 tests/flow.py 中的模拟设备和临时账号。检查共享工具可调用、撤回后同一连接列表为空且调用不触发上游、API 可见性、轮换测试凭据和删除服务。真实涂鸦硬件及多副本负载需另行验证。


[双实例并发、数据库连接池及故障接管测试](Cluster-Load.md)
