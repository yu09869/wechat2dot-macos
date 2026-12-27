# 在一台新的 Mac 上安装

## 先确认账号和机器

手机微信中要有 ClawBot，ChatGPT 需要一个已有的 Dot、添加私人 MCP 服务器的入口和事件订阅能力。Platform 需要能创建并关联 Tunnel。先读[权限清单](dot.md)，缺少这些能力时，本机安装本身不能开通。

在登录用户的终端中运行下面的命令。看到开发者工具路径就可以继续。若提示找不到，运行 `xcode-select --install`，在系统弹窗完成安装后重试。

```sh
xcode-select -p
uname -m
```

`arm64` 使用 Apple Silicon 发行包，`x86_64` 使用 Intel 发行包。在 Apple Silicon 上优先使用原生终端。使用当前图形登录用户，主目录需归本人所有，安装路径不能是符号链接或其他人可写的目录。

## 获取和检查脚本

在本仓库 GitHub 首页点 **Code → Download ZIP**。解压后在 Finder 右键项目文件夹，选择“服务 → 新建位于文件夹位置的终端”。也可以用 Git 克隆项目，在包含 `install.sh` 和 `bridge` 的目录打开终端。

```sh
less install.sh
less scripts/manage.py
./install.sh
```

`less` 按 q 退出。安装器只准备程序，不会创建账号、索取密钥、加载后台服务或更改电源管理。**不要给安装脚本加 sudo。**

脚本检查已存在的安装目录和同名用户启动项。若已有其他版本，停止操作，先确认其来源、微信绑定和订阅。不要将运行目录移进 Git、清空或覆盖它。此版仅面向全新安装，未提供自动迁移工具。

| 安装内容 | 固定版本与检查方式 |
| --- | --- |
| [wechat2dot](https://github.com/AndreLYL/wechat2dot/commit/57a19da77b4add05282f2ce122fdd83041783b04) | `v0.2.0-alpha.2`，检出前核对完整提交 ID |
| [uv](https://github.com/astral-sh/uv/releases/tag/0.14.0) | `0.14.0`，按 CPU 架构核对压缩包的 SHA-256 |
| [OpenAI tunnel-client](https://github.com/openai/tunnel-client/releases/tag/v0.0.23) | `v0.0.23`，按 CPU 架构核对发行包 SHA-256，保留配套文件 |
| Python 与依赖 | 独立安装 Python 3.11.18，按上游 `uv.lock` 冻结依赖，包含扫码模块 |

**安装成功后**按[连接现有 Dot](dot.md)继续。完整运行目录为 `~/.local/share/wechat2dot/`。仓库本身可以移到其他普通目录。运行目录包含绝对路径，不能直接搬家。

## 需要代理的网络

默认直连。安装器为减少凭据混入，使用单独的临时目录和干净的环境。如果下载超时，先确认网络可以访问 GitHub、发行附件及 Python 包源。已使用可信的本机 HTTP 代理时，可以只为这一次安装设置代理。把 `PORT` 改成数字，禁止嵌入账号密码。

```sh
W2D_DOWNLOAD_PROXY=http://127.0.0.1:PORT ./install.sh
```

这个变量只用于获取代码和依赖，与运行时的 `./bridge proxy` 无关。运行时代理和回调 DNS 见[网络排错](troubleshooting.md)。

### 可选的回调兼容补丁

少数本机代理能建立 TLS 连接，却在分两次写入 HTTP 请求头和正文时断开。已知符合这个现象的全新安装可改用 `./install.sh --proxy-fix`。该选项只适用于此固定版本，先读[补丁](../patches/callback-write.patch)。已经安装的用户不要为了试补丁而删除运行目录。

补丁只针对通过本机代理发往 `connectors.api.openai.com` 的小型 HTTPS POST，合并请求头和长度一致的正文，最大 16 KiB。不改签名、证书检查、回调白名单或重试语义。它不会批准任何主机，实际回调仍需单独核验。默认安装不会应用此补丁。
