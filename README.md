# wechat2dot for macOS

**在微信里给已有的 ChatGPT Dot 发任务，让它把进度和结果回到同一个微信会话。** 这是一套中文部署指南和 Mac 管理脚本，适合本人通过微信 ClawBot 使用。默认在本机运行，无需租服务器、配置域名或对公网开放端口。

[开始安装](docs/installation.md) · [连接 Dot 与微信](docs/dot.md) · [排查收不到消息](docs/troubleshooting.md) · [可选合盖助手](optional/lid/README.md) · [隐私与卸载](SECURITY.md)

基于 [AndreLYL/wechat2dot v0.2.0-alpha.2](https://github.com/AndreLYL/wechat2dot/blob/v0.2.0-alpha.2/README.md)，采用 [MCP Events](https://developers.openai.com/plugins/build/mcp-events) 和 [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)。本仓库维护 macOS 安装和管理工具。收发引擎由上游项目提供。独立社区项目，处于 Alpha 阶段。

## 能做什么

| 你在微信发 | 你在微信收到 |
| --- | --- |
| 先回复“开始了”，再计算 17 × 24，最后带上标记 B29 | 一条进度消息，随后一条包含 408 和 B29 的结果 |
| 把这段文字整理成三项行动计划 | Dot 使用已有能力完成后，把结果发回原会话 |

以上是验收示例。先测纯文字，再按需测试文件。附件、语音、工具权限和使用额度受[上游能力](https://github.com/AndreLYL/wechat2dot/blob/v0.2.0-alpha.2/docs/CAPABILITIES.md)与实际账号限制。

```mermaid
sequenceDiagram
    participant W as 微信 ClawBot
    participant M as Mac 桥接
    participant D as 已有的 Dot
    M->>W: 轮询本人绑定的微信消息
    W-->>M: 返回新任务
    M->>D: 发送已签名的消息 ID 事件
    D->>M: 经私人隧道读取正文
    M-->>D: 返回这条消息
    D->>M: 调用工具回复进度和结果
    M->>W: 投递到原会话
```

**Mac 需要保持登录、清醒和联网。** 退出终端不影响已经启动的后台服务。电脑关机后，微信收发暂停。Dot 可以在云端继续工作，桥接必须先收到微信消息才能触发它。[部署位置怎么选](docs/hosting.md)

## 开始前

- 微信已有 ClawBot，可在手机上确认绑定。一个绑定只运行一个接收程序。
- ChatGPT 已有要使用的 Dot，能添加私人自定义 MCP 服务器、选择 Tunnel 并订阅事件。以账号和工作区实际权限为准，仅凭套餐名称无法判断。
- 有 OpenAI Platform 组织的隧道管理与运行权限。桥接本身不调用模型接口，运行密钥只需要 `Tunnels Read + Use`。
- 使用 Apple Silicon 或 Intel Mac 的普通登录用户。安装需要 Apple 命令行工具。Intel 路径已提供，尚未在 Intel 真机验收。

## 第一次接入

**1. 下载和安装**　用 GitHub 的 **Code → Download ZIP** 解压，在仓库根目录打开终端。也可以复制 **Code → HTTPS** 中的地址，用 `git clone` 下载。先阅读[安装说明](docs/installation.md)，确认没有同名旧安装，再运行。

```sh
./install.sh
```

**2. 绑定本人微信**　按[连接指南](docs/dot.md)先建立私人 Tunnel、关联工作区、创建受限密钥。以下命令逐条运行。初始化时在隐藏提示里输入 Tunnel ID 和运行密钥。扫码只在本机进行。

```sh
./bridge init
./bridge login
./bridge start
./bridge status
```

**3. 让 Dot 接收事件**　在 ChatGPT 创建私人插件，给原来的 Dot 启用它。依次完成[核验回调主机](docs/dot.md#callback)、[订阅事件与启用收信](docs/dot.md#subscribe)。指南提供可直接发给 Dot 的提示词。只扫码或只创建插件都不足以开始自动收信。

**4. 在手机验收**　检查 `bound`、`enabled`、`tunnel_ready` 均为 `true`，`active_subscriptions` 为 `1`。从微信发带新标记的测试消息，确认手机上先收到进度，再收到正确结果。检查失败时从[故障定位表](docs/troubleshooting.md#delivery)开始。

## 日常使用

| 目的 | 在仓库根目录操作 |
| --- | --- |
| 检查脱敏状态 | `./bridge status` |
| 停止并移除登录启动项 | `./bridge stop` |
| 启动并设置登录自动运行 | `./bridge start` |
| 保留隧道，暂停收信 | 依次执行 `./bridge stop`、`./bridge pause`、`./bridge start` |
| 重新启用收信 | 确认只有一个接收端，再依次执行 `./bridge stop`、`./bridge resume`、`./bridge start` |
| 换即将到期的运行密钥 | 保持后台已加载，运行 `./bridge rotate-key` |
| 查看所有命令 | `./bridge --help` |

默认安装不使用管理员权限、不更改睡眠策略。可选的[合盖助手](optional/lid/README.md)涉及系统级设置，请先读完风险与恢复方法。

## 安全、测试与来源

密钥、微信凭据、订阅和消息数据库都在仓库之外的本机私有目录中。**不要上传运行目录、聊天截图、授权二维码或日志。** Dot 要处理的消息和附件会经过所用服务。详见[数据边界和安全退出](SECURITY.md)。

[本地测试方法](tests/README.md)说明如何离线验证工具和合盖策略。通过离线测试后仍需在自己的账号上做手机验收。

本仓库代码使用 [MIT 许可证](LICENSE)。感谢 [AndreLYL/wechat2dot](https://github.com/AndreLYL/wechat2dot)、[cd233ljx/wechat-dot-bridge](https://github.com/cd233ljx/wechat-dot-bridge) 及上游贡献者。[归属与第三方许可](NOTICE.md)列出了版本和各自来源。
