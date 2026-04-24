#!/bin/sh

set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PREFIX=${PREFIX:-"$HOME/.local"}
BIN_DIR="$PREFIX/bin"
LIB_DIR="$PREFIX/share/armbian-drcom"
SYSTEMD_DIR=${XDG_CONFIG_HOME:-"$HOME/.config"}/systemd/user

log() {
  printf '%s\n' "$*"
}

blank_line() {
  printf '\n'
}

warn() {
  printf '%s\n' "警告: $*" >&2
}

need_sudo() {
  if [ "$(id -u)" -eq 0 ]; then
    printf '%s' ""
    return 0
  fi

  if command -v sudo >/dev/null 2>&1; then
    printf '%s' "sudo"
    return 0
  fi

  warn "需要 root 权限安装系统依赖，但当前既不是 root 也没有 sudo。"
  warn "请使用 root 运行安装脚本，或先安装 sudo。"
  exit 1
}

APT_SUDO=$(need_sudo)

is_armbian() {
  [ -f /etc/armbian-release ]
}

install_packages() {
  packages="$*"
  [ -n "$packages" ] || return 0

  log "检测到缺失依赖，准备安装: $packages"
  if ! command -v apt-get >/dev/null 2>&1; then
    warn "未找到 apt-get，无法自动安装依赖。请手动安装: $packages"
    exit 1
  fi

  if [ -n "$APT_SUDO" ]; then
    $APT_SUDO apt-get update
    $APT_SUDO apt-get install -y $packages
  else
    apt-get update
    apt-get install -y $packages
  fi
}

ensure_required_deps() {
  missing_packages=""

  command -v python3 >/dev/null 2>&1 || missing_packages="$missing_packages python3"
  command -v ping >/dev/null 2>&1 || missing_packages="$missing_packages iputils-ping"
  command -v systemctl >/dev/null 2>&1 || missing_packages="$missing_packages systemd"
  command -v locale >/dev/null 2>&1 || missing_packages="$missing_packages locales"

  install_packages "$missing_packages"
}

has_chinese_locale() {
  if ! command -v locale >/dev/null 2>&1; then
    return 1
  fi

  locale -a 2>/dev/null | grep -Eiq '^(zh_CN|zh_CN\.utf8|zh_CN\.UTF-8)$'
}

ask_yes_no() {
  prompt="$1"
  default_answer="$2"

  if [ ! -t 0 ]; then
    [ "$default_answer" = "y" ]
    return $?
  fi

  while true; do
    if [ "$default_answer" = "y" ]; then
      suffix="[Y/n]"
    else
      suffix="[y/N]"
    fi

    printf '%s ' "$prompt $suffix"
    IFS= read -r answer
    answer=${answer:-$default_answer}

    case "$answer" in
      y|Y|yes|YES)
        return 0
        ;;
      n|N|no|NO)
        return 1
        ;;
      *)
        log "请输入 y 或 n。"
        ;;
    esac
  done
}

setup_chinese_locale_support() {
  blank_line
  log "正在检查中文命令行支持，用于更稳定地显示中文 WLAN SSID。"
  log "这通常需要 UTF-8 locale，部分环境还需要 console 字体配置。"

  if has_chinese_locale; then
    log "检测到系统已具备中文 locale 支持，跳过自动安装。"
    return 0
  fi

  log "未检测到可用的中文 locale，开始自动安装并生成中文环境支持。"
  install_packages "locales console-setup"

  if command -v locale-gen >/dev/null 2>&1; then
    if [ -n "$APT_SUDO" ]; then
      $APT_SUDO locale-gen zh_CN.UTF-8
    else
      locale-gen zh_CN.UTF-8
    fi
  fi

  if has_chinese_locale; then
    log "中文 locale 已生成完成。"
  else
    warn "未能确认 zh_CN.UTF-8 已生成，请稍后手动检查 'locale -a' 输出。"
  fi

  if command -v update-locale >/dev/null 2>&1; then
    if ask_yes_no "是否将系统默认语言环境设置为 zh_CN.UTF-8？" "n"; then
      if [ -n "$APT_SUDO" ]; then
        $APT_SUDO update-locale LANG=zh_CN.UTF-8
      else
        update-locale LANG=zh_CN.UTF-8
      fi
      log "已设置默认 LANG=zh_CN.UTF-8，重新登录后生效。"
    else
      log "已保留当前默认语言环境，不修改 LANG。"
    fi
  fi

  log "中文命令行支持配置完成。"
  log "如果你通过 SSH 使用，请确认本地终端也使用 UTF-8 编码和支持中文字体。"
}

if is_armbian; then
  log "检测到当前系统为 Armbian。"
else
  warn "未检测到 /etc/armbian-release，当前系统可能不是 Armbian。将按 Debian/Ubuntu 兼容方式继续安装。"
fi

ensure_required_deps
setup_chinese_locale_support

mkdir -p "$BIN_DIR" "$LIB_DIR" "$SYSTEMD_DIR"

install -m 755 "$SCRIPT_DIR/armbian-drcom" "$BIN_DIR/armbian-drcom"
install -m 644 "$SCRIPT_DIR/drcom_login.py" "$LIB_DIR/drcom_login.py"

cat > "$BIN_DIR/armbian-drcom" <<EOF
#!/bin/sh
set -eu
PYTHON_BIN=\
\${PYTHON_BIN:-python3}
TARGET_SCRIPT="$LIB_DIR/drcom_login.py"

if ! command -v "\$PYTHON_BIN" >/dev/null 2>&1; then
  printf '%s\\n' "错误: PATH 中未找到 python3" >&2
  exit 127
fi

exec "\$PYTHON_BIN" "\$TARGET_SCRIPT" "\$@"
EOF

chmod 755 "$BIN_DIR/armbian-drcom"

cat > "$SYSTEMD_DIR/armbian-drcom.service" <<EOF
[Unit]
Description=Armbian DrCom 自动登录监控服务
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=$BIN_DIR/armbian-drcom monitor
Restart=always
RestartSec=10

[Install]
WantedBy=default.target
EOF

if command -v systemctl >/dev/null 2>&1; then
  systemctl --user daemon-reload >/dev/null 2>&1 || true
fi

blank_line
log "安装完成"
log "命令已安装到: $BIN_DIR/armbian-drcom"
log "Python 主程序位于: $LIB_DIR/drcom_login.py"
log "用户服务文件位于: $SYSTEMD_DIR/armbian-drcom.service"
blank_line
log "如果 '$BIN_DIR' 还没有加入 PATH，请将下面这一行加入 shell 配置文件:"
log "export PATH=\"$BIN_DIR:\$PATH\""
blank_line
log "首次请先执行: armbian-drcom setup"
log "配置完成后启用后台服务: systemctl --user enable --now armbian-drcom.service"
