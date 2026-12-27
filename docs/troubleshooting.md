# 从故障现象定位问题

在本仓库根目录运行 `./bridge status`。先保留现状，不要为了排错删数据库、重新扫码或重复创建隧道。首次接入请按[连接 Dot](dot.md)依次操作。

<a id="delivery"></a>
## 微信发出后，消息停在哪一步？

先在手机给已绑定的机器人发一条带新标记的无敏感内容，例如“只回复 TEST-71”。按表从上往下找第一个没通过的环节。以下预期适用于已经完成订阅并启用收信的用户。

| 检查点 | 正常情况 | 如果不满足 |
| --- | --- | --- |
| Mac | 已登录安装时的用户，机器清醒且在线 | 唤醒或重新登录，检查网络，运行 `./bridge start`。Dot 在云端，微信收发程序仍在 Mac 上 |
| 本机配置 | `configured` 和 `has_key` 为真 | 检查当前用户和安装状态。密钥文件存在仍可能过期。首次接入缺少配置才用 `./bridge init` |
| 微信身份 | `bound` 为真 | 先停服务，再运行 `./bridge login`，在本人手机确认后重新启动 |
| 隧道与插件 | `tunnel_ready` 为真，原 Dot 可调用 `get_weixin_status` | 检查隧道所属组织、关联的 ChatGPT 工作区、运行密钥、插件权限、出站 HTTPS |
| 回调和订阅 | `callback_approved` 为真，`active_subscriptions` 为 `1` | [核验回调主机](dot.md#callback)，检查原 Dot 的事件任务是否启用、是否需要续订 |
| 收信 | `enabled` 为真，且只有这一台设备接收 | 确认没有其他桥接进程后，按下文[恢复收信](#maintenance)。改为启用后再发新消息 |
| Dot 已处理 | 原 Dot 的活动里能看到事件任务、读信和回复操作 | 核对任务是否等待权限、登录或用户输入。回 ChatGPT 完成授权。检查未完成来信 |
| 微信已显示 | 手机收到一条带测试标记的回复 | 查看该条消息的发送状态，按下文处理，不要尝试换标记重发同一笔重要操作 |

可以请原 Dot 这样检查待办，避免在诊断时把消息内容或连接信息带入聊天。

> 用 wechat2dot 的 get_weixin_status 和 list_pending_weixin_messages 检查有效订阅数、最近事件错误和待办情况，只说明数量与错误类别。对于刚处理的测试消息，如已有消息 ID，请用 get_weixin_send_status 查发送状态。不要读取正文、输出标识符或重发。

| 结果 | 怎么处理 |
| --- | --- |
| `queued` | 回复已在队列中。检查收发是否启用、网络是否畅通，稍后复查 |
| `accepted` | 微信接口已经受理，到手机上确认是否实际出现。不要自动补发 |
| `uncertain` | 接口结果不确定，消息可能已经送达。先人工核对手机，保持原记录，不自动重试 |
| 只有等待提示或正在输入 | 桥接本身可能会报告等待。让 Dot 检查未完成任务及授权。明确要发文字进度时，用 `reply_weixin_message` 并指定 `final=false`，单独的 `report_weixin_progress` 不发消息 |

## 安装、扫码、插件与回调

| 现象 | 处理方法 |
| --- | --- |
| `invalid_tunnel_id` 或列表里找不到隧道 | 用完整的 `tunnel_` 开头的 ID。核对个人组织、目标工作区和 `Tunnels Read + Use` 权限。[OpenAI 权限说明](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) |
| `installation_exists`、`key_already_exists` 或 `login_already_bound` | 已有安装、密钥或微信身份，先查状态，跳过已完成的操作 |
| `already_running` 或 `login_busy` | 结束旧终端中的扫码或前台服务，停止后台服务再试。不要删除锁文件、并行开两个接收程序 |
| `unsafe_owner`、`unsafe_permissions` 或 `unsafe_path` | 使用安装时的普通用户，检查私有目录和文件归属。避免共享盘、同步盘和符号链接。私人状态目录应为 `0700`，其中的凭据文件为 `0600`。不要用 `sudo` 跑桥接或放宽为所有人可读 |
| 二维码过期、要求手机验证 | 过期后在停服状态重新运行 `./bridge login`。如果要求验证码，只在本机隐藏提示中输入。被限制时按手机提示处理 |
| 插件能查状态，却没有事件 | 核对工作区允许事件任务、插件已在原 Dot 启用。用[订阅提示](dot.md#subscribe)建立真实的 `weixin.message` 任务 |
| `callback_not_allowed` | 首次订阅常见。只批准本次通过独立核验的精确主机名。不要输入完整 URL、IP 地址或通配符 |
| `challenge_failed`、`callback_tls_failed`、`callback_redirect` | 检查 Mac 的日期与时间、证书、实际回调主机、网络是否改写请求。保留 HTTPS 证书校验和禁止重定向的保护。修复后回原 Dot 重新尝试 |
| `subscription_conflict`、`callback_gone` 或订阅数从 1 变 0 | 查看原 Dot 的活动和订阅到期时间。冲突时先查明已有任务归属，再取消确认过时的那一项。失效后在原 Dot 重新订阅，核对待办，避免重复执行 |
| 能发文字但发不回文件 | 核对媒体网络和文件大小。Dot 的 `sandbox:` 路径不能直接交给桥接读取。小文本可让 Dot 用 `stage_weixin_attachment` 暂存，再用 `reply_weixin_attachment` 回传。[上游附件说明](https://github.com/AndreLYL/wechat2dot/blob/v0.2.0-alpha.2/docs/CAPABILITIES.md) |

## 网络与代理

先分清是哪条连接失败。微信扫码和收信需要访问微信 iLink，隧道通常访问 `api.openai.com`，事件投递使用实际核验过的回调主机，附件还有独立的媒体服务。浏览器能打开网页仍需检查后台进程所用的网络。

`dns_rejected` 或 `callback_dns_blocked` 可能来自代理返回的模拟地址。先检查 DNS、系统时间和网络策略，保留公网地址限制。不要通过关闭 TLS 校验或开放公网入站端口来修复。[上游网络排查](https://github.com/AndreLYL/wechat2dot/blob/v0.2.0-alpha.2/docs/CONNECT_DOT.md#network)

只有已在本机运行可信的 HTTP 代理、且需要该代理时才改配置。把 `PORT` 换成自己的端口号，不要附带账号密码。恢复直连时将中间一行换成 `./bridge proxy off`。

```sh
./bridge stop
./bridge proxy http://127.0.0.1:PORT
./bridge start
./bridge status
```

运行时代理作用于 Tunnel 控制面和事件回调。微信 iLink 与附件的默认网络配置不会随之改变。仅有 DNS 问题时，可在停服后执行 `./bridge callback-dns google`，让事件回调使用上游支持的 Google DNS 解析。该选项涉及把域名交给第三方解析，默认关闭。恢复默认用 `./bridge callback-dns system`，再启动桥接。下载依赖的代理是[独立设置](installation.md)。

### 订阅期限

优先让原 Dot 续订。若确实需要桥接在本地把当前有效订阅保留到取消为止，先核对任务归属，依次执行 `./bridge stop`、`./bridge subscription-forever`、`./bridge start`。在本机按提示确认。这只修改当前绑定的本地订阅期限，无法延长运行密钥、恢复平台已停止的任务或解除权限限制。要取消，请在原 Dot 中取消对应订阅并复查。

<a id="maintenance"></a>
## 暂停、恢复、换密钥

- **临时停服务**用 `./bridge stop`。用 `./bridge start` 恢复进程。单纯重启会保留之前的收发开关。
- **暂停微信收发，保留隧道**依次执行 `./bridge stop`、`./bridge pause`、`./bridge start`。
- **恢复微信收发**先确认没有其他收信实例，再依次执行 `./bridge stop`、`./bridge resume`、`./bridge start` 和 `./bridge status`。
- **结束使用**应先在原 Dot 取消对应事件任务和订阅，核对订阅数，再停止服务。若不再使用专用密钥，去 Platform 撤销它。

### Tunnel 运行密钥即将到期

1. 在原组织的 [API keys](https://platform.openai.com/settings/organization/api-keys) 创建仅有 `Tunnels Read + Use` 的新密钥。安排在没有消息处理时更换。
2. 保持服务运行，执行 `./bridge rotate-key`。在本机隐藏提示中输入新密钥。该命令会短暂停服并尝试恢复运行。
3. 执行 `./bridge status`，请原 Dot 再查一次 `get_weixin_status`，从手机发带新标记的消息。正常轮换时，验证新密钥工作后再撤销旧密钥。若轮换失败，确认是否已恢复旧密钥，查明错误后再试。

**疑似泄露时优先撤销泄露的密钥**，即使需要暂时中断服务。更换运行密钥、续订事件任务和重新扫码是三件独立的事。某一项到期时，先定位再操作。

如果轮换时断电或中断，看到 `rotation.previous` 或 `rotation.pending` 时不要再次粘贴密钥。先停止桥接，确认哪个运行密钥仍有效。`rotation.previous` 是旧密钥文件，`rotation.pending` 是准备切换的新文件，当前生效文件名为 `tunnel-runtime-key`。只在原本机私有目录内恢复文件，保留原权限，不要输出内容或通过聊天转发。无法确认时，在 Platform 撤销可疑密钥，创建新的受限密钥。在服务停止时把旧文件移到本机受保护的位置，让 `./bridge init` 补齐缺失的运行密钥，再启动和验收。

## 公开求助请只给必要信息

提供 macOS 版本、CPU 架构、软件版本、失败步骤、固定错误码、相关状态的布尔值和数量。不要上传私人运行目录、数据库、终端原始日志、二维码、验证码、密钥、完整回调 URL、标识符、个人路径或聊天截图。用虚构的测试消息描述预期与实际差异即可。
