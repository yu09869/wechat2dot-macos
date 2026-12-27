#!/bin/sh
set -eu
export PATH=/usr/bin:/bin:/usr/sbin:/sbin LC_ALL=C
unset CDPATH ENV BASH_ENV
cd /
fail() { echo "$*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || fail '需要管理员手动卸载。详见 README.md。'
name=local.wechat2dot.lid
bin=/Library/PrivilegedHelperTools/$name
job=/Library/LaunchDaemons/$name.plist
marker=/private/var/db/$name.owned
for file in "$job" "$bin"; do
    [ -f "$file" ] && [ ! -L "$file" ] && [ "$(stat -f %u "$file")" = 0 ] || fail "未确认安装，请检查 $file"
done
[ "$(plutil -extract Label raw "$job")" = "$name" ] &&
    [ "$(plutil -extract ProgramArguments.0 raw "$job")" = "$bin" ] &&
    [ "$(plutil -extract ProgramArguments.1 raw "$job")" = --uid ] &&
    [ "$(plutil -extract ProgramArguments.2 raw "$job")" = "${SUDO_UID:-}" ] ||
    fail '安装方式或用户不匹配，拒绝移除。请联系安装者。'
if launchctl print "system/$name" >/dev/null 2>&1; then
    launchctl bootout "system/$name"
fi
n=0
while launchctl print "system/$name" >/dev/null 2>&1 ||
    pgrep -f '^/Library/PrivilegedHelperTools/local\.wechat2dot\.lid --uid [0-9]+$' >/dev/null; do
    [ "$n" -lt 30 ] || fail '服务仍在退出，暂未移除。请稍后重试。'
    n=$((n + 1))
    sleep 1
done
if [ -e "$marker" ] || [ -L "$marker" ]; then
    [ -f "$marker" ] && [ ! -L "$marker" ] && [ "$(stat -f '%u:%l' "$marker")" = 0:1 ] ||
        fail '恢复标记异常，请人工检查。'
    pmset -a disablesleep 0
    [ "$(pmset -g | awk '$1=="SleepDisabled" {print $2;exit}')" = 0 ] || fail '尚未确认睡眠恢复。'
    rm -f "$marker"
fi
rm -f "$job" "$bin"
echo '已卸载合盖助手。微信桥接和凭据未改动。'
pmset -g | awk '$1=="SleepDisabled" {print;exit}'
