# 绿荫枢纽 v1.2.0

本版将 WebAssembly 前端迁移至 .NET 10 Blazor Static SSR。API 进程同时提供网站和外部 JWT API。登录会话改用站点 Cookie，升级后需要重新登录。旧版浏览器配置不再挂载到 wwwroot。

## 单实例升级

1. 备份业务库、身份库、代理和应用配置。在隔离实例验证恢复。沿用原数据库和表前缀。启动时的 EnsureCreated 不会升级已有表结构。
2. 为两个连接字符串设置不同的 Application Name。单实例可从业务池上限 6、身份池上限 4 开始，最小连接数 0，空闲回收 60 秒，每 10 秒检查一次。按数据库全实例容量调整。
3. 持久化 KeysDirectory，限制目录权限。TrustedProxy 使用最后一跳代理地址。代理必须覆盖 X-Forwarded-Proto，保留 Host，并禁止缓存账户、登录及动态页面。代理 IP 变化时同步更新。
4. 默认注册 /signin-oidc 和 /signout-callback-oidc。旧客户端可启用 Oidc__LegacyCallbacks=true，注册 /authentication/login-callback 和不含尾斜杠的站点 origin 作为退出目的地。限定 AllowedHosts。
5. 停止并保留旧容器，避免两版同时连接设备。启动新镜像，检查 /api/health、首页版本、受保护页面跳转及登录退出。验证 Redis、设备状态和数据库连接数。回滚时先停止新版，再恢复原容器名及代理配置。
6. 小智握手返回 401 或 403 后，当前进程暂停自动重连 15 分钟。可在更正配置后手动停用并启用。重启或切换实例会丢失此冷却状态。临时网络错误仍使用退避策略。

## 本地验证

按 [SSR 验证](SSR-Verification.md) 发布到 artifacts/release 后运行 tests/website.py。设置 HUB_TEST_LEGACY=1 可测试旧客户端回调。另将 API 发布至 artifacts/retry-check 后运行 tests/retry_check.py，验证模拟 401、403、503 与手动恢复。镜像测试使用 tests/image_smoke.py 指定的本地测试标签。测试只接入隔离的数据库、身份服务和模拟设备。
