#!/bin/sh
set -eu
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
name=local.wechat2dot.lid
bin=/Library/PrivilegedHelperTools/$name
if [ ! -x "$bin" ] || [ -L "$bin" ] || [ "$(stat -f %u "$bin")" != 0 ]; then
    echo '未找到已安装的系统合盖助手。'
    exit 1
fi
if launchctl print "system/$name" 2>/dev/null | grep -q 'state = running'; then
    echo '系统服务正在运行。'
else
    echo '未确认系统服务在运行。'
fi
"$bin" --check
