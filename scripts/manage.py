"""Personal macOS launcher for the pinned upstream engine. Runtime files stay outside Git."""
from __future__ import annotations

import getpass
import json
import os
from pathlib import Path
import plistlib
import re
import sqlite3
import subprocess
import sys
import time
import warnings
from contextlib import closing

from wechat2dot.onboarding import approve_callback, new_file, prepare
from wechat2dot.platform import check_private_path as private, reject_links, sync_directory
from wechat_dot_bridge.cli import acquire_lock
from wechat_dot_bridge.errors import BridgeError
from wechat_dot_bridge.net_transport import proxy_port

LABEL = "local.wechat2dot.bridge"
HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:openai|chatgpt)\.com")
USAGE = """用法
  ./bridge init | login | start | stop | status
  ./bridge allow-callback HOST
  ./bridge resume | pause | subscription-forever | rotate-key
  ./bridge proxy off | proxy http://127.0.0.1:端口
  ./bridge callback-dns system | callback-dns google
登录和更改配置前请先 stop。轮换密钥时保持服务已加载。"""


class Problem(Exception):
    """Messages in this exception must be safe for a local terminal."""


def hidden(prompt):
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise Problem("仅可在本机交互式终端输入。请勿重定向或录屏。")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(prompt).strip()


def new_key():
    value = hidden("粘贴专用 Tunnels Read + Use 运行密钥（隐藏输入）：")
    if not re.fullmatch(r"sk-[a-zA-Z0-9_-]{20,512}", value) or value.startswith("sk-admin-"):
        raise Problem("密钥格式无效。管理密钥不可用于运行。")
    return value


def confirm(message):
    if not sys.stdin.isatty() or input(message + " 输入 YES 确认：").strip() != "YES":
        raise Problem("已取消。")


def run(*argv, timeout=35):
    return subprocess.run(argv, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)


def replace_private(path, text):
    private(path)
    pending = path.with_name(path.name + ".pending")
    new_file(pending, text)
    os.replace(pending, path)
    sync_directory(path.parent)


def qr_login(state, dns):
    from wechat_dot_bridge.login import start_login, poll_login, _read_state
    from wechat_dot_bridge.transport import configure_network
    import qrcode

    if not sys.stderr.isatty() or not sys.stdin.isatty():
        raise Problem("请在本机终端扫码，请勿截图或转发。")
    configure_network(dns)
    with acquire_lock(state / "worker.lock"):
        info = start_login(state)
        if info.get("bound"):
            raise Problem("已经绑定，无需重复扫码。")
        qr = qrcode.QRCode(border=3)
        qr.add_data(_read_state(state)["qrcode_img_content"])
        qr.make(fit=True)
        stream = sys.stderr
        try:
            stream.write("\033[?1049h\033[2J\033[H本人微信扫一扫，在手机上确认。请勿分享二维码。\n")
            qr.print_ascii(out=stream, invert=True)
            stream.flush()
            while True:
                pin = None
                if info.get("requires_phone_verification"):
                    pin = hidden("输入手机提示的验证码（隐藏输入）：")
                    if not re.fullmatch("[0-9]{1,16}", pin):
                        raise Problem("验证码格式不符。")
                info = poll_login(state, verify_code=pin)
                if info.get("bound"):
                    return
                if info["status"] in {"expired", "already_bound", "verify_code_blocked"}:
                    raise Problem("未取得新绑定。请检查二维码有效期、既有绑定及手机验证提示。")
                time.sleep(2)
        finally:
            stream.write("\033[2J\033[H\033[?1049l")
            stream.flush()


class Bridge:
    def __init__(self, home):
        self.base = private(home / ".local/share/wechat2dot", directory=True)
        private(self.base / ".macos-bridge-v1")
        self.client = reject_links(self.base / "tunnel/tunnel-client")
        self.root = self.base / "runtime"
        self.cfg = self.root / "bridge.json"
        self.profile = self.root / "tunnel.yaml"
        self.key = self.root / "tunnel-runtime-key"
        self.state = self.root / "state"
        self.domain = f"gui/{os.getuid()}"
        self.job = f"{self.domain}/{LABEL}"
        self.plist = home / "Library/LaunchAgents" / (LABEL + ".plist")

    def config(self):
        private(self.root, directory=True)
        private(self.state, directory=True)
        cfg = json.loads(private(self.cfg).read_text())
        if cfg.get("state_dir") != str(self.state) or cfg.get("lock_dir") != str(self.root / "locks"):
            raise Problem("运行目录不匹配，请勿移动已有安装。")
        return cfg

    def init(self):
        if not self.cfg.exists():
            identifier = hidden("粘贴 Tunnel ID（隐藏输入）：")
            if not re.fullmatch(r"tunnel_(?:[a-z0-9]{4}_)?[a-z0-9]{32}", identifier):
                raise Problem("Tunnel ID 格式不符。")
            prepare(self.root, identifier, self.client)
        self.config()
        profile = private(self.profile).read_text()
        if " -m wechat2dot " in profile and " -I -m wechat2dot " not in profile:
            replace_private(self.profile, profile.replace(" -m wechat2dot ", " -I -m wechat2dot ", 1))
        if not self.key.exists():
            new_file(self.key, new_key())
            sync_directory(self.root)
        self.doctor()
        print("本地配置通过检查，未验证在线授权。已存在的文件和运行密钥均保留。")

    def doctor(self):
        self.config()
        private(self.key)
        private(self.profile)
        if run(self.client, "doctor", "--profile-file", self.profile, "--json").returncode:
            raise Problem("隧道配置检查失败，请检查客户端、文件权限与运行密钥。")

    def ready(self):
        try:
            url = private(self.root / "health.url")
            result = run(self.client, "health", "--url-file", url,
                         "--require-control-plane-poll", "--json", timeout=6)
            health = json.loads(result.stdout)
            return result.returncode == 0 and all(
                health.get(k, {}).get("ok") is True for k in ("healthz", "readyz", "control_plane_poll"))
        except (OSError, ValueError, AttributeError, subprocess.TimeoutExpired):
            return False

    def loaded(self):
        return run("/bin/launchctl", "print", self.job).returncode == 0

    def status(self):
        report = dict(configured=self.profile.is_file(), has_key=self.key.is_file(),
                      loaded=self.loaded(), tunnel_ready=self.ready(), bound=False, enabled=False,
                      callback_approved=False, active_subscriptions=0)
        if not self.cfg.exists():
            return report
        cfg = self.config()
        report["callback_approved"] = bool(cfg.get("callback_hosts"))
        db = self.state / "bridge.sqlite3"
        if db.exists():
            with closing(sqlite3.connect(private(db).as_uri() + "?mode=ro", uri=True, timeout=3)) as con:
                con.execute("PRAGMA query_only = ON")
                tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if "binding" in tables:
                    row = con.execute("SELECT enabled FROM binding LIMIT 1").fetchone()
                    report.update(bound=bool(row), enabled=bool(row and row[0]))
                if "subscriptions" in tables:
                    report["active_subscriptions"] = con.execute(
                        "SELECT count(*) FROM subscriptions WHERE status='active' "
                        "AND (expires_at=0 OR expires_at>?)", (time.time(),)).fetchone()[0]
                if "event_metadata" in tables:
                    row = con.execute("SELECT value FROM event_metadata WHERE key='observed_host'").fetchone()
                    if row:
                        report["observed_host"] = row[0] if HOST.fullmatch(row[0]) else "not_verified"
        return report

    def settings(self):
        args = [str(self.client), "run", "--profile-file", str(self.profile)]
        proxy = self.config().get("callback_proxy")
        if proxy is not None:
            proxy_port(proxy)
            args.extend(["--control-plane.http-proxy", proxy])
        return dict(Label=LABEL, ProgramArguments=args, RunAtLoad=True, KeepAlive=True,
                    WorkingDirectory=str(self.base), ThrottleInterval=30, ExitTimeOut=30, Umask=0o077,
                    StandardOutPath="/dev/null", StandardErrorPath="/dev/null",
                    EnvironmentVariables={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "en_US.UTF-8",
                                          "TMPDIR": str(self.base / "tmp"), "PYTHONNOUSERSITE": "1"})

    def own_plist(self):
        if not self.plist.exists():
            return False
        with private(self.plist).open("rb") as fp:
            conf = plistlib.load(fp)
        if conf != self.settings():
            raise Problem("发现同名但内容不同的 LaunchAgent，拒绝接管。")
        return True

    def start(self):
        self.doctor()
        if not self.status()["bound"]:
            raise Problem("请先执行 ./bridge login 完成本人的微信绑定。")
        agents = reject_links(self.plist.parent)
        agents.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.loaded():
            if not self.own_plist():
                raise Problem("有同名进程，请先排查。")
            return
        if not self.own_plist():
            new_file(self.plist, plistlib.dumps(self.settings()).decode())
        if run("/bin/launchctl", "bootstrap", self.domain, self.plist).returncode:
            if not self.loaded() and self.own_plist():
                self.plist.unlink()
            raise Problem("未能加载 LaunchAgent。请在图形登录的用户终端检查同名服务。")

    def stop(self):
        ours = self.own_plist()
        if self.loaded():
            if not ours or run("/bin/launchctl", "bootout", self.job).returncode:
                raise Problem("未停止服务，请先核对当前账户和 LaunchAgent。")
        if ours:
            self.plist.unlink()
        for _ in range(60):
            if not self.loaded() and not self.ready():
                try:
                    if self.state.exists():
                        with acquire_lock(self.state / "worker.lock"):
                            pass
                    return
                except BlockingIOError:
                    pass
            time.sleep(0.5)
        raise Problem("服务尚未完全停止，请稍后重试。")

    def rotate(self):
        if not self.loaded() or not self.own_plist():
            raise Problem("轮换前请先加载桥接服务。")
        private(self.key)
        pending = self.root / "rotation.pending"
        previous = self.root / "rotation.previous"
        if previous.exists() or pending.exists():
            raise Problem("有上次轮换残留，先按故障指南恢复。")
        print("暂停几分钟进行在线验证。请确保没有进行中的微信任务。")
        new_file(pending, new_key())
        try:
            self.stop()
            os.rename(self.key, previous)
            try:
                os.rename(pending, self.key)
                sync_directory(self.root)
                self.start()
                for _ in range(45):
                    time.sleep(2)
                    if self.ready():
                        break
                else:
                    raise Problem("新密钥未能建立连接。")
            except BaseException:
                self.stop()
                os.replace(previous, self.key)
                sync_directory(self.root)
                self.start()
                raise Problem("轮换未通过，已放回原密钥并重新加载，请用 status 检查。") from None
            previous.unlink()
            sync_directory(self.root)
            print("新密钥已通过隧道轮询检查。验收回信后，请在 Platform 撤销旧密钥。")
        finally:
            pending.unlink(missing_ok=True)

    def offline(self, action, value):
        cfg = self.config()
        if action == "login":
            qr_login(self.state, cfg.get("weixin_dns", "system"))
            print("微信已绑定。下一步启动桥接并在 Dot 订阅事件。")
        elif action == "allow-callback":
            if not HOST.fullmatch(value) or value != self.status().get("observed_host"):
                raise Problem("只接受本次已观察到的 OpenAI 或 ChatGPT 子域名。请先发起订阅。")
            confirm(f"请独立核对 {value} 的来源。仅允许已验证的完整主机名。")
            approve_callback(self.cfg, value)
            print("已记录。启动桥接后请让 Dot 重新订阅。")
        elif action in {"proxy", "callback-dns"}:
            if action == "proxy":
                if value == "off":
                    cfg.pop("callback_proxy", None)
                else:
                    proxy_port(value)
                    cfg["callback_proxy"] = value
            else:
                if value not in {"system", "google"}:
                    raise Problem("请选择 system 或 google。")
                cfg["callback_dns"] = value
            with acquire_lock(self.state / "worker.lock"):
                replace_private(self.cfg, json.dumps(cfg, indent=2) + "\n")
            print("配置已更新。下次 start 生效。")
        else:
            args = [sys.executable, "-I", "-m", "wechat2dot", "--config", self.cfg, action]
            if action == "resume":
                info = self.status()
                if not info["bound"] or not info["callback_approved"] or info["active_subscriptions"] != 1:
                    raise Problem("需要有微信绑定、已核验的回调和一个有效订阅。")
                confirm("确认没有别的进程、电脑或机器人接收同一绑定的消息。")
                args.append("--confirm-single-consumer")
            elif action == "subscription-forever":
                confirm("仅延长本地已有订阅，无法延长平台权限。确认接受长期订阅。")
            if run(*args).returncode:
                raise Problem("上游拒绝操作，请检查绑定、订阅、文件权限及其他收信进程。")
            print("已更新，请用 ./bridge status 核对。")

    def dispatch(self, action, value=None):
        with acquire_lock(self.base / "manager.lock"):
            if action == "status":
                print(json.dumps(self.status(), indent=2))
            elif action == "start":
                self.start()
                print("后台服务已加载，下次登录会自动启动。请稍后运行 ./bridge status 检查隧道。")
            elif action == "stop":
                self.stop()
                print("服务已停止，登录启动项已移除。微信绑定、订阅和消息状态已保留。")
            elif action == "rotate-key":
                self.rotate()
            elif self.loaded() or self.plist.exists():
                raise Problem("修改前先执行 ./bridge stop，完成后再执行 ./bridge start。")
            elif action == "init":
                self.init()
            else:
                self.offline(action, value)


def main(argv):
    os.umask(0o077)
    if not argv or argv == ["--help"]:
        print(USAGE)
        return 0
    valid = {1: {"init", "login", "start", "stop", "status", "resume", "pause",
                 "subscription-forever", "rotate-key"}, 2: {"allow-callback", "proxy", "callback-dns"}}
    if argv[0] not in valid.get(len(argv), set()):
        print(USAGE, file=sys.stderr)
        return 2
    try:
        Bridge(Path.home()).dispatch(*argv)
        return 0
    except Problem as error:
        print(error, file=sys.stderr)
    except (KeyboardInterrupt, EOFError):
        print("已中断，请检查本地状态。", file=sys.stderr)
    except BlockingIOError:
        print("另一项管理操作或收信进程仍在运行。", file=sys.stderr)
    except BridgeError as error:
        category = error.code if error.code in {"login_already_bound", "dns_rejected", "network_timeout",
                                                 "already_running", "login_not_started"} else "bridge_error"
        print(f"微信操作未完成（{category}），请查看故障指南。", file=sys.stderr)
    except Exception:
        print("操作失败。请检查运行目录、网络、权限及故障指南。原始错误未输出，以免泄露隐私。", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
