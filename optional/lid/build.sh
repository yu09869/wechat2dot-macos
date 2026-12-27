#!/bin/sh
# Normal user only. No access to live services or power settings.
set -eu
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
unset CDPATH
umask 077
cd "$(dirname "$0")"
[ "$(id -u)" -ne 0 ] || { echo '请用普通用户编译。' >&2; exit 1; }
tmp=$(mktemp -d)
trap 'rm -f "$tmp/test" "$tmp/helper"; rmdir "$tmp"' EXIT
clang -std=c11 -Wall -Wextra -Werror test.c -o "$tmp/test"
"$tmp/test"
clang -O2 -Wall -Wextra -Werror -fobjc-arc -framework Foundation -framework IOKit LidGuard.m -o "$tmp/helper"
codesign --force --sign - "$tmp/helper"
codesign --verify --strict "$tmp/helper"
if [ "${1:-}" = --test ]; then exit 0; fi
[ "$#" -eq 0 ] || { echo '用法 ./build.sh [--test]' >&2; exit 1; }
[ ! -L build ] && [ ! -e build ] || { echo 'build 目录已存在，请先自行检查并移走旧构建。' >&2; exit 1; }
mkdir build
mv "$tmp/helper" build/local.wechat2dot.lid
shasum -a 256 build/local.wechat2dot.lid
