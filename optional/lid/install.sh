#!/bin/sh
# Run manually from this directory after reviewing the source and building
# as a normal user. The only input from build/ is a hash-checked binary.
set -eu
export PATH=/usr/bin:/bin:/usr/sbin:/sbin LC_ALL=C
unset CDPATH ENV BASH_ENV
umask 077
fail() { echo "$*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || fail '需要管理员手动安装。详见 README.md。'
[ "$#" = 1 ] && [ "${#1}" = 64 ] || fail '请提供刚才构建时显示的 SHA-256。'
case "$1" in *[!a-f0-9]*) fail 'SHA-256 格式无效。' ;; esac
uid=${SUDO_UID:-}
case "$uid" in ''|0|*[!0-9]*) fail '请由本机登录用户使用 sudo 安装。' ;; esac
[ "$(stat -f %u /dev/console)" = "$uid" ] || fail '请使用当前图形登录用户安装。'

name=local.wechat2dot.lid
bin=/Library/PrivilegedHelperTools/$name
job=/Library/LaunchDaemons/$name.plist
marker=/private/var/db/$name.owned
src=build/$name
for dir in /Library/LaunchDaemons /Library/PrivilegedHelperTools; do
    [ -d "$dir" ] && [ ! -L "$dir" ] && [ "$(stat -f %u "$dir")" = 0 ] || fail "检查系统目录 $dir"
    case "$(stat -f %Sp "$dir")" in ?????w*|????????w*) fail "系统目录可由其他用户写入 $dir" ;; esac
done
for item in "$bin" "$job" "$marker"; do
    [ ! -e "$item" ] && [ ! -L "$item" ] || fail "已有安装或恢复标记，请先检查 $item"
done
if launchctl print "system/$name" >/dev/null 2>&1; then fail '同名服务已存在。'; fi
[ "$(pmset -g | awk '$1=="SleepDisabled" {print $2;exit}')" = 0 ] || fail '睡眠开关不为 0 或不可读，停止安装。'
[ -d build ] && [ ! -L build ] && [ -f "$src" ] && [ ! -L "$src" ] &&
    [ "$(stat -f %u "$src")" = "$uid" ] || fail '请先在当前目录构建并核对文件。'

# Copy into a root-only directory first. No user-owned executable or plist
# is loaded as root. The service UID is the invoking local account's UID.
stage=$(mktemp -d /private/var/tmp/local.wechat2dot.lid.XXXXXXXX)
trap 'rm -f "$stage/helper" "$stage/job.plist"; rmdir "$stage"' EXIT
cat "$src" > "$stage/helper"
cd /
digest=$(/usr/bin/env -i PATH="$PATH" /usr/bin/shasum -a 256 "$stage/helper")
[ "${digest%% *}" = "$1" ] || fail '摘要不符，停止安装。'
codesign --verify --strict "$stage/helper"
cat > "$stage/job.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0">
<dict>
  <key>Label</key><string>$name</string>
  <key>ProgramArguments</key>
  <array><string>$bin</string><string>--uid</string><string>$uid</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>ExitTimeOut</key><integer>25</integer>
  <key>Umask</key><integer>63</integer>
  <key>StandardErrorPath</key><string>/dev/null</string>
  <key>StandardOutPath</key><string>/dev/null</string>
</dict>
</plist>
PLIST
plutil -lint "$stage/job.plist" >/dev/null
install -o root -g wheel -m 0755 "$stage/helper" "$bin"
if ! install -o root -g wheel -m 0644 "$stage/job.plist" "$job"; then
    rm -f "$bin"
    exit 1
fi
if ! launchctl bootstrap system "$job"; then
    if ! launchctl print "system/$name" >/dev/null 2>&1; then rm -f "$job" "$bin"; fi
    fail '未能加载系统服务，检查 ./status.sh 和 README.md。'
fi
echo '已加载合盖助手。请用普通账户执行 ./status.sh 核验。'
