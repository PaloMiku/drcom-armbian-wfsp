# drcom-armbian-wfsp

适用于 Armbian 命令行/TTY 环境的 DrCom 登录工具，基于 `SD-SchoolNetAutologin` 仓库中的登录流程实现，并支持 `systemd --user` 托管自动重登。

## 安装

执行安装脚本：

```bash
./install.sh
```

安装脚本会先做这些事：

- 检查当前是否为 Armbian 环境，如果不是则按 Debian/Ubuntu 兼容方式继续
- 检查并安装必需依赖：`python3`、`iputils-ping`、`systemd`、`locales`
- 自动检查中文 locale 支持；如果缺失则自动安装相关依赖并生成 `zh_CN.UTF-8`
- 写入本地命令和 `systemd --user` 服务文件

默认安装路径：

- 命令：`~/.local/bin/armbian-drcom`
- Python 主程序：`~/.local/share/armbian-drcom/drcom_login.py`
- 用户服务：`~/.config/systemd/user/armbian-drcom.service`

如果 `~/.local/bin` 还没在 `PATH` 里，把下面一行加入你的 shell 配置文件：

```bash
export PATH="$HOME/.local/bin:$PATH"
```

## 中文支持说明

安装脚本会自动检查中文命令行支持是否可用。

这个步骤主要用于：

- 改善 TTY/SSH 环境下中文显示
- 为显示中文 WLAN SSID 提供更完整的 UTF-8 locale 支持

脚本会尝试安装：

- `locales`
- `console-setup`

并自动执行：

- `locale-gen zh_CN.UTF-8`

如果需要，还会进一步询问你是否将系统默认 `LANG` 设置为 `zh_CN.UTF-8`。

注意：

- 如果你通过 SSH 使用，终端本身也需要启用 UTF-8 编码
- 终端字体如果不支持中文，即使 locale 正确也可能仍然显示方块或乱码

## 首次使用

首次先运行：

```bash
armbian-drcom setup
```

脚本会用中文交互方式询问：

- 登录服务器 IP
- 登录路径
- 是否使用 HTTPS
- HTTP 方法
- 登录账号 / 学号
- 登录密码
- ping 检测目标
- 登录成功匹配字符串

配置会保存在：

```text
~/.config/armbian-drcom/config.json
```

配置文件权限会设置为 `600`。

如果你直接运行：

```bash
armbian-drcom
```

而本地还没有账号密码，它也会自动进入交互初始化流程。

## 用法

执行一次登录：

```bash
armbian-drcom
```

重新配置账号和参数：

```bash
armbian-drcom setup
```

查看当前配置，密码会自动打码：

```bash
armbian-drcom show-config
```

查看最近一次运行状态：

```bash
armbian-drcom status
```

手动启动监控模式：

```bash
armbian-drcom monitor
```

查看帮助：

```bash
armbian-drcom --help
```

## systemd 用户服务

配置完成后启用后台托管：

```bash
systemctl --user enable --now armbian-drcom.service
```

常用命令：

- `systemctl --user status armbian-drcom.service`
- `journalctl --user -u armbian-drcom.service -f`
- `systemctl --user restart armbian-drcom.service`

如果这是无桌面、长时间在线的 Armbian 设备，并且希望退出登录后服务仍继续运行，执行：

```bash
sudo loginctl enable-linger "$USER"
```

## 更新

后续更新推荐直接执行：

```bash
./update.sh
```

它会自动完成这些步骤：

- 如果当前目录是 git 仓库，则执行 `git pull --ff-only`
- 重新执行 `./install.sh`
- 重新加载 `systemd --user` 配置
- 如果服务已启用，则自动重启 `armbian-drcom.service`

如果当前目录不是 git 仓库，它会跳过 `git pull`，只执行重新安装和服务处理。

## 默认行为

- 登录地址：`http://221.1.64.43/drcom/login`
- 请求方法：`GET`
- ping 检测目标：`8.8.8.8`
- 连续失败 3 次后触发重新登录

## 卸载

```bash
./uninstall.sh
```
