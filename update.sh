#!/bin/sh

set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SERVICE_NAME="armbian-drcom.service"

log() {
  printf '%s\n' "$*"
}

blank_line() {
  printf '\n'
}

is_git_repo() {
  git -C "$SCRIPT_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1
}

update_repo() {
  if ! command -v git >/dev/null 2>&1; then
    log "未找到 git，跳过仓库拉取。"
    return 0
  fi

  if ! is_git_repo; then
    log "当前目录不是 git 仓库，跳过 git pull。"
    return 0
  fi

  if ! git -C "$SCRIPT_DIR" rev-parse --abbrev-ref --symbolic-full-name '@{u}' >/dev/null 2>&1; then
    log "当前分支未配置上游分支，跳过 git pull。"
    return 0
  fi

  log "正在拉取仓库更新..."
  git -C "$SCRIPT_DIR" pull --ff-only
}

restart_service() {
  if ! command -v systemctl >/dev/null 2>&1; then
    log "未找到 systemctl，跳过服务重载与重启。"
    return 0
  fi

  systemctl --user daemon-reload >/dev/null 2>&1 || true

  if systemctl --user list-unit-files "$SERVICE_NAME" >/dev/null 2>&1; then
    if systemctl --user is-enabled "$SERVICE_NAME" >/dev/null 2>&1; then
      log "正在重启用户服务..."
      systemctl --user restart "$SERVICE_NAME"
      return 0
    fi
  fi

  log "用户服务尚未启用，请手动执行: systemctl --user enable --now $SERVICE_NAME"
}

update_repo
blank_line
log "正在重新安装 armbian-drcom..."
"$SCRIPT_DIR/install.sh"
blank_line
restart_service
blank_line
log "更新流程完成。"
