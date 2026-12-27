# Mac 关机后怎么收微信

这套接入里，微信客户端主动取新消息，签名事件再触发已有 Dot。[Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) 还需要本地客户端持续向 OpenAI 取任务。桥接进程停止时，微信消息无法通过这条路径及时唤起 Dot。

| 场景 | 预期 |
| --- | --- |
| Mac 开机、用户已登录、机器清醒联网 | 登录启动项可在关闭终端后继续收发 |
| Mac 合盖 | 通常会睡眠，按需研究[可选的插电策略](../optional/lid/README.md) |
| Mac 睡眠、关机或用户退出登录 | 此安装无法继续实时桥接。可用手机 ChatGPT 直接联系原 Dot |
| Dot 的云电脑 | [官方说明](https://learn.chatgpt.com/docs/dots/computers-and-apps)支持用户设备离线时继续云端任务，未承诺任意后台程序持续运行。本指南不依赖此能力 |
| 常开的 NAS、Linux 小主机或云主机 | 可评估[上游 Docker 方案](https://github.com/AndreLYL/wechat2dot/blob/v0.2.0-alpha.2/docs/DOCKER.md)。需要持久化私有存储、出站 HTTPS、故障恢复及单实例运行 |

如果密钥只能留在 Mac，另外一台机器不能在 Mac 断电后独立完成认证。更换部署位置前要重新确定凭据保管范围。不要同时运行两套真实消费者，也不要把 macOS 二进制、用户路径或私人运行目录放进公开镜像。

选托管平台时应单独核实空闲休眠、免费额度超限、磁盘回收、出站网络与账号验证。这个仓库不代为开通任何云服务。
