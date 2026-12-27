#!/bin/bash
# macOS Bash 3.2+. Install software only. No login, service or power changes.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
unset CDPATH

die() { printf '安装中止，%s\n' "$*" >&2; exit 1; }
usage() { printf '用法  ./install.sh [--proxy-fix]\n'; }
[[ $# -le 1 ]] || { usage >&2; exit 2; }
case "${1:-}" in
    "") fix=0 ;;
    --proxy-fix) fix=1 ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac

[[ $EUID != 0 ]] || die '请使用当前登录用户，勿用 sudo。'
[[ $(uname -s) == Darwin ]] || die '仅支持 macOS。'
case "$(uname -m)" in
    arm64)
        uv_arch=aarch64
        uv_hash=9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1
        tunnel_arch=arm64
        tunnel_hash=945de1baef2786169f61ea487e6ba5d97ceaa675fa4d4be6f96908eba70232e7 ;;
    x86_64)
        uv_arch=x86_64
        uv_hash=07fdb9ee2c47f75a690aa112499a47795d16f4d4c6003e1fb039d129a7f75f45
        tunnel_arch=amd64
        tunnel_hash=26de56db159b428c583e29ddeaf5fdce29847c42bf9cd3b2e05c33ff9fdf11ee ;;
    *) die '无法识别处理器架构。' ;;
esac
tag=v0.2.0-alpha.2
commit=57a19da77b4add05282f2ce122fdd83041783b04
repo=$(cd -P "$(dirname "$0")" && pwd -P)
patch="$repo/patches/callback-write.patch"
if ((fix)); then [[ -f $patch && ! -L $patch ]] || die '未找到回调兼容补丁。'; fi
[[ ${HOME:-} == /* && $HOME != / && -d $HOME && $(cd "$HOME" && pwd -P) == "$HOME" ]] ||
    die '需要真实、非符号链接的用户主目录。'
base="$HOME/.local/share/wechat2dot"
agent="$HOME/Library/LaunchAgents/local.wechat2dot.bridge.plist"
[[ ! -e $base && ! -L $base ]] || die '已有安装目录。为保护凭据，未覆盖任何内容。'
[[ ! -e $agent && ! -L $agent ]] || die '已有同名 LaunchAgent，请先确认原有部署。'
xcode-select -p >/dev/null 2>&1 || die '请先执行 xcode-select --install，装好命令行工具再重试。'

# Refuse shared writable parents. Never change permissions of existing paths.
for parent in "$HOME" "$HOME/.local" "$HOME/.local/share"; do
    [[ ! -L $parent ]] || die '安装路径含符号链接。'
    if [[ ! -e $parent ]]; then mkdir -m 700 "$parent"; fi
    [[ -d $parent && -O $parent ]] || die '安装路径不属于当前用户。'
    mode=$(stat -f '%OLp' "$parent")
    (( (8#$mode & 022) == 0 )) || die '安装路径允许其他用户写入。'
done
mkdir -m 700 "$base" || die '无法创建专属安装目录。'
created=$(stat -f '%d:%i' "$base")
cleanup() {
    local rc=$?
    trap - EXIT
    if [[ $rc != 0 && ! -L $base && -d $base && ! -e $base/runtime &&
          ! -e $base/.macos-bridge-v1 && $(stat -f '%d:%i' "$base") == "$created" ]]; then
        rm -rf -- "$base"
        printf '安装未完成。检查网络和上面的错误后再试。\n' >&2
    fi
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
mkdir -m 700 "$base/tmp" "$base/bin" "$base/tunnel"
tmp=$(mktemp -d "$base/tmp/setup.XXXXXXXX")
# Keep Git, uv and build tools away from user configuration, tokens and caches.
sandbox=(/usr/bin/env -i PATH="$PATH" HOME="$tmp" TMPDIR="$tmp" LANG=en_US.UTF-8)
if [[ -n ${W2D_DOWNLOAD_PROXY:-} ]]; then
    [[ $W2D_DOWNLOAD_PROXY =~ ^http://127\.0\.0\.1:([1-9][0-9]{0,4})$ ]] &&
        (( BASH_REMATCH[1] <= 65535 )) || die '下载代理只支持 http://127.0.0.1:端口。'
    sandbox+=(https_proxy="$W2D_DOWNLOAD_PROXY" HTTPS_PROXY="$W2D_DOWNLOAD_PROXY")
fi
download() {
    local url=$1 file=$2 expected=$3 actual
    "${sandbox[@]}" curl -q --fail --show-error --silent --location \
        --proto '=https' --proto-redir '=https' --connect-timeout 25 --max-time 900 \
        --retry 3 --retry-delay 2 --output "$file" "$url"
    actual=$("${sandbox[@]}" shasum -a 256 < "$file")
    [[ ${actual%% *} == "$expected" ]] || die '下载文件的 SHA-256 不匹配，未解压执行。'
}

printf '1/4  获取并核对 wechat2dot %s\n' "$tag"
git_cmd=("${sandbox[@]}" GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0 git
         -c http.version=HTTP/1.1 -c http.lowSpeedLimit=32 -c http.lowSpeedTime=60)
for attempt in 1 2 3; do
    if "${git_cmd[@]}" clone -q --no-checkout --single-branch --depth 1 --branch "$tag" \
        https://github.com/AndreLYL/wechat2dot.git "$tmp/source-$attempt"; then
        mv "$tmp/source-$attempt" "$base/app"
        break
    fi
    [[ $attempt != 3 ]] || die 'GitHub 上游下载失败。'
    sleep 2
done
[[ $("${git_cmd[@]}" -C "$base/app" rev-parse HEAD) == "$commit" ]] || die '上游版本校验失败。'
"${git_cmd[@]}" -C "$base/app" checkout -q --detach "$commit"
if ((fix)); then
    "${git_cmd[@]}" -C "$base/app" apply --check "$patch"
    "${git_cmd[@]}" -C "$base/app" apply "$patch"
fi

printf '2/4  获取并校验 uv 和 OpenAI tunnel-client\n'
download "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-$uv_arch-apple-darwin.tar.gz" \
    "$tmp/uv.tar.gz" "$uv_hash"
download "https://github.com/openai/tunnel-client/releases/download/v0.0.23/tunnel-client-v0.0.23-darwin-$tunnel_arch.zip" \
    "$tmp/tunnel.zip" "$tunnel_hash"
"${sandbox[@]}" tar -xzf "$tmp/uv.tar.gz" -C "$tmp"
uv="$base/bin/uv"
install -m 700 "$tmp/uv-$uv_arch-apple-darwin/uv" "$uv"
"${sandbox[@]}" unzip -qj "$tmp/tunnel.zip" -d "$base/tunnel"
chmod 700 "$base/tunnel/tunnel-client"
[[ -f $base/tunnel/LICENSE && -f $base/tunnel/NOTICE ]] || die 'Tunnel 发行包缺少许可文件。'

printf '3/4  安装独立 Python 和上游锁定的依赖\n'
(
    cd "$base/app"
    "${sandbox[@]}" UV_PYTHON_INSTALL_DIR="$base/python" UV_PYTHON_BIN_DIR="$base/bin" \
        UV_CACHE_DIR="$tmp/cache" UV_LINK_MODE=copy UV_HTTP_RETRIES=3 UV_HTTP_TIMEOUT=90 \
        "$uv" --no-config sync --managed-python --python 3.11.18 \
        --frozen --no-dev --extra setup --no-editable
)
printf '4/4  检查本机安装（不连接微信或 OpenAI）\n'
rm -rf -- "$tmp"
"$base/app/.venv/bin/python" -I -B -c \
    'import mcp, qrcode, wechat2dot, wechat_dot_bridge; assert wechat2dot.__version__ == "0.2.0a2"'
"$base/tunnel/tunnel-client" --version >/dev/null
printf '%s\n' "$commit" > "$base/.macos-bridge-v1"
printf '安装完成。回到本仓库执行 ./bridge init。请勿把密钥写进命令行。\n'
