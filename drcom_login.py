#!/usr/bin/env python3
"""Armbian TTY 环境下的 DrCom 登录与监控工具。"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


APP_NAME = "armbian-drcom"
DEFAULT_LOGIN_IP = "221.1.64.43"
DEFAULT_LOGIN_PATH = "/drcom/login"
DEFAULT_METHOD = "GET"
DEFAULT_PING_TARGET = "8.8.8.8"
HTTP_TIMEOUT = 10
USER_AGENT = "Mozilla/5.0"


def config_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / APP_NAME / "config.json"


def status_path() -> Path:
    base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    return base / APP_NAME / "status.json"


def default_config() -> dict[str, Any]:
    return {
        "login_ip": DEFAULT_LOGIN_IP,
        "use_https": False,
        "login_path": DEFAULT_LOGIN_PATH,
        "method": DEFAULT_METHOD,
        "params": {
            "callback": "dr1003",
            "DDDDD": "",
            "upass": "",
            "0MKKey": "123456",
            "R1": "0",
            "R2": "",
            "R3": "1",
            "R6": "0",
            "para": "00",
            "v6ip": "",
            "terminal_type": "1",
            "lang": "zh-cn",
            "jsVersion": "4.2.1",
        },
        "ping_target": DEFAULT_PING_TARGET,
        "ping_interval_sec": 60,
        "ping_timeout_sec": 2,
        "consecutive_failures_threshold": 3,
        "backoff_attempt_sec": 60,
        "success_check_string": "",
    }


def merge_config(data: dict[str, Any]) -> dict[str, Any]:
    merged = default_config()
    merged.update({k: v for k, v in data.items() if k != "params"})
    params = merged["params"].copy()
    params.update(data.get("params", {}))
    merged["params"] = params
    return merged


def load_config() -> dict[str, Any]:
    path = config_path()
    if not path.exists():
        return default_config()

    with path.open("r", encoding="utf-8") as handle:
        return merge_config(json.load(handle))


def save_config(config: dict[str, Any]) -> Path:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2)
        handle.write("\n")
    path.chmod(stat.S_IRUSR | stat.S_IWUSR)
    return path


def load_status() -> dict[str, Any]:
    path = status_path()
    if not path.exists():
        return {}

    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def save_status(status: dict[str, Any]) -> Path:
    path = status_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(status, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    path.chmod(stat.S_IRUSR | stat.S_IWUSR)
    return path


def update_status(**entries: Any) -> None:
    status = load_status()
    status.update(entries)
    status["updated_at"] = int(time.time())
    save_status(status)


def format_timestamp(timestamp: Any) -> str:
    if not timestamp:
        return "-"

    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(timestamp)))
    except (TypeError, ValueError):
        return "-"


def print_status() -> int:
    status = load_status()
    if not status:
        print("当前还没有运行状态记录。")
        print("请先执行 `armbian-drcom` 或启动 `armbian-drcom monitor`。")
        return 0

    print("当前运行状态")
    print(f"最后更新时间: {format_timestamp(status.get('updated_at'))}")
    print(f"最近一次登录时间: {format_timestamp(status.get('last_login_at'))}")
    print(f"最近一次登录结果: {status.get('last_login_result', '-')}")
    print(f"最近一次 HTTP 状态码: {status.get('last_login_http_status', '-')}")
    print(f"最近一次登录错误: {status.get('last_login_error', '-') or '-'}")
    print(f"最近一次登录响应预览: {status.get('last_login_preview', '-') or '-'}")
    print(f"最近一次 ping 时间: {format_timestamp(status.get('last_ping_at'))}")
    print(f"最近一次 ping 目标: {status.get('last_ping_host', '-')}")
    print(f"最近一次 ping 结果: {status.get('last_ping_result', '-')}")
    print(f"连续失败次数: {status.get('consecutive_failures', 0)}")
    return 0


def masked_config(config: dict[str, Any]) -> dict[str, Any]:
    data = json.loads(json.dumps(config))
    password = data.get("params", {}).get("upass", "")
    if password:
        data["params"]["upass"] = "*" * 8
    return data


def prompt_if_empty(prompt: str, current: str = "") -> str:
    suffix = f" [{current}]" if current else ""
    value = input(f"{prompt}{suffix}: ").strip()
    return value or current


def setup_config() -> dict[str, Any]:
    config = load_config()
    params = config["params"]

    print(f"INFO: 正在配置 {APP_NAME}")
    config["login_ip"] = prompt_if_empty("登录服务器 IP", str(config.get("login_ip", DEFAULT_LOGIN_IP)))
    config["login_path"] = prompt_if_empty("登录路径", str(config.get("login_path", DEFAULT_LOGIN_PATH)))

    https_default = "y" if config.get("use_https") else "n"
    use_https = input(f"是否使用 HTTPS? [y/N] [{https_default}]: ").strip().lower()
    if use_https:
        config["use_https"] = use_https in {"y", "yes"}

    method = prompt_if_empty("HTTP 方法", str(config.get("method", DEFAULT_METHOD))).upper()
    config["method"] = method if method in {"GET", "POST"} else DEFAULT_METHOD

    params["DDDDD"] = prompt_if_empty("登录账号 / 学号 DDDDD", str(params.get("DDDDD", "")))

    password = getpass.getpass("登录密码 / upass [留空则保持当前值]: ")
    if password:
        confirm = getpass.getpass("再次输入密码确认: ")
        if password != confirm:
            print("ERROR: 两次输入的密码不一致", file=sys.stderr)
            raise SystemExit(2)
        params["upass"] = password

    config["ping_target"] = prompt_if_empty("Ping 检测目标", str(config.get("ping_target", DEFAULT_PING_TARGET)))
    config["success_check_string"] = prompt_if_empty(
        "登录成功匹配字符串",
        str(config.get("success_check_string", "")),
    )

    path = save_config(config)
    print(f"INFO: 配置已保存到 {path}")
    return config


def ensure_credentials(config: dict[str, Any], interactive: bool) -> dict[str, Any]:
    params = config["params"]
    missing_user = not str(params.get("DDDDD", "")).strip()
    missing_password = not str(params.get("upass", "")).strip()
    if not (missing_user or missing_password):
        return config

    if not interactive:
        raise RuntimeError(
            f"{config_path()} 中缺少登录凭据，请先执行 '{APP_NAME} setup'"
        )

    print("INFO: 未找到本地登录凭据，开始交互式初始化")
    return setup_config()


def build_url(config: dict[str, Any]) -> str:
    protocol = "https" if config.get("use_https") else "http"
    return f"{protocol}://{config['login_ip']}{config['login_path']}"


def build_params(config: dict[str, Any]) -> dict[str, str]:
    params = {k: str(v) for k, v in config.get("params", {}).items()}
    params["v"] = str(int(time.time() * 1000) % 10000)
    return params


def request_login(method: str, url: str, params: dict[str, str]) -> tuple[int, str, str | None]:
    try:
        if method == "GET":
            query = urllib.parse.urlencode(params)
            request_url = f"{url}?{query}"
            req = urllib.request.Request(request_url, method="GET")
            req.add_header("User-Agent", USER_AGENT)
        else:
            body = urllib.parse.urlencode(params).encode()
            req = urllib.request.Request(url, data=body, method="POST")
            req.add_header("Content-Type", "application/x-www-form-urlencoded")
            req.add_header("User-Agent", USER_AGENT)

        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as response:
            text = response.read().decode(errors="ignore")
            return response.getcode(), text, None
    except urllib.error.HTTPError as exc:
        return exc.code, "", f"HTTP {exc.code}: {exc.reason}"
    except urllib.error.URLError as exc:
        return -1, "", f"URL error: {exc.reason}"
    except Exception as exc:  # pragma: no cover
        return -1, "", f"{type(exc).__name__}: {exc}"


def do_login(config: dict[str, Any]) -> int:
    url = build_url(config)
    method = str(config.get("method", DEFAULT_METHOD)).upper()
    success_check = str(config.get("success_check_string", ""))

    print(f"INFO: login endpoint {url}")
    print(f"INFO: 请求方式 {method}")

    status, body, error = request_login(method, url, build_params(config))
    success = status == 200 and (success_check in body if success_check else True)

    if error:
        print(f"ERROR: 登录请求失败: {error}", file=sys.stderr)
    else:
        preview = body.strip().replace("\n", " ")[:240]
        print(f"INFO: 响应预览: {preview}")

    print(f"INFO: HTTP 状态码 {status}")
    print(f"INFO: 登录{'成功' if success else '失败'}")

    update_status(
        last_login_at=int(time.time()),
        last_login_result="成功" if success else "失败",
        last_login_http_status=status,
        last_login_error=error or "",
        last_login_preview=(body.strip().replace("\n", " ")[:240] if body else ""),
    )
    return 0 if success else 1


def run_ping(host: str, timeout: int) -> bool:
    try:
        result = subprocess.run(
            ["ping", "-c", "1", "-W", str(timeout), host],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return result.returncode == 0
    except FileNotFoundError as exc:
        raise RuntimeError("未找到 ping 命令") from exc


def monitor(config: dict[str, Any]) -> int:
    host = str(config.get("ping_target", DEFAULT_PING_TARGET))
    interval = int(config.get("ping_interval_sec", 60) or 60)
    timeout = int(config.get("ping_timeout_sec", 2) or 2)
    threshold = int(config.get("consecutive_failures_threshold", 3) or 3)
    backoff = int(config.get("backoff_attempt_sec", 60) or 60)
    failures = 0

    print(f"INFO: 开始通过 ping {host} 监控网络连通性")
    while True:
        ping_ok = run_ping(host, timeout)
        update_status(
            last_ping_at=int(time.time()),
            last_ping_host=host,
            last_ping_result="成功" if ping_ok else "失败",
            consecutive_failures=failures,
        )

        if ping_ok:
            if failures:
                print("INFO: 网络连通性已恢复")
            failures = 0
            update_status(consecutive_failures=0)
        else:
            failures += 1
            print(f"WARN: ping 检测失败 {failures}/{threshold}")
            update_status(consecutive_failures=failures)
            if failures >= threshold:
                print("WARN: 达到失败阈值，开始尝试重新登录")
                do_login(config)
                failures = 0
                update_status(consecutive_failures=0)
                time.sleep(backoff)
                continue

        time.sleep(interval)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog=APP_NAME,
        description="Armbian/TTY 环境下的 DrCom 登录与监控工具",
    )
    subparsers = parser.add_subparsers(dest="command")

    login_parser = subparsers.add_parser("login", help="执行一次登录")
    login_parser.add_argument("--no-prompt", action="store_true", help="缺少凭据时直接失败，不进入交互录入")

    subparsers.add_parser("setup", help="交互式创建或更新本地配置")
    subparsers.add_parser("show-config", help="显示当前配置，密码会打码")
    subparsers.add_parser("status", help="显示最近一次运行状态")
    subparsers.add_parser("monitor", help="监控网络并在离线时自动登录")

    return parser.parse_args()


def main() -> int:
    args = parse_args()
    command = args.command or "login"

    if command == "setup":
        setup_config()
        return 0

    if command == "show-config":
        print(json.dumps(masked_config(load_config()), indent=2, ensure_ascii=False))
        return 0

    if command == "status":
        return print_status()

    interactive = sys.stdin.isatty() and command == "login" and not getattr(args, "no_prompt", False)
    config = ensure_credentials(load_config(), interactive=interactive)

    if command == "monitor":
        return monitor(config)

    return do_login(config)


if __name__ == "__main__":
    raise SystemExit(main())
