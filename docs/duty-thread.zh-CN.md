[English](duty-thread.md) | 简体中文

# 一直在线的值班线程

`listener/` 里的监听会话只有在你开着它时才有用。如果你用 claude.ai 的 Project，可以让一个项目线程来做这件事：由一个服务让它在 Mac 上保持可用，有新内容时由 `notifier.py` 叫醒。

这套做法只在作者自己的 Mac 上用过，依赖的 Claude Code 功能可能会变（核对时的版本是 2.1.358）。

## 运行的是什么

- **托管服务**（`run-thread-server.sh`）：由 launchd 启动，在 `screen` 里为一个线程运行 `claude remote-control`。线程进程退出后，launchd 约一分钟内让两者恢复。
- **通知程序**（`notifier.py`）：给线程发一条只带编号的消息，不带 Muse 写的文字。任务一直等着时，10 分钟后提醒一次，之后每小时一次。叫不醒线程时，在 Mac 上弹通知。
- **启动器**（`claude-launcher.c`）：一个小程序，只启动 Anthropic 签名的 Claude Code，而且只有这一种用法。macOS 按程序路径记住文件权限，而 Claude Code 每个版本的路径都不同；启动器的路径不变。

## 怎么设置

需要：`~/.local/bin/claude` 处的 Claude Code，已登录 claude.ai；Xcode 命令行工具（`xcode-select --install`）。

1. 运行 `./install.sh`。它也会把线程的规则复制到 `~/.local/share/muse-bridge/duty/`。
2. 运行 `cd ~/.local/share/muse-bridge/duty && claude`，信任这个文件夹，再用 `/exit` 退出。不要把这个文件夹加进桌面 App：一个文件夹只能由一个程序托管。
3. 在同一个文件夹里运行 `claude remote-control`，先让它开着。
4. 在 claude.ai 的项目里开一个线程，让它在 Mac 的这个文件夹里工作。发一条消息，确认它会回答。
5. 找会话编号：在 claude.ai/code 打开这个线程的会话，看网址。结尾是 `session_...`，写成 `cse_...`，下划线后面的字符不变。
6. 写进 `~/.local/share/muse-bridge/state/config.json`：`"notify_session": "cse_..."`。
7. 停掉第 3 步的命令，然后运行 `./install.sh` 和 `./install-thread-server.sh`。
8. 试一下：让助手留一条言，看线程会不会告诉你。

设了 `notify_session` 之后，`listener/` 里的会话就不再监听，不会重复处理。

## 两个可选设置

都写在 `state/config.json` 里。

- `"notify_coordinator": "cse_..."`：项目协调者的会话。线程等你回答弹窗时，收不到别的消息；设了这一项，有内容在排队时会告诉协调者。
- `"hide_duty_session": true`：让这个会话不出现在本机桌面 App 的侧边栏。App 靠历史文件开头的一个字段认出后台会话并隐藏它。重启后历史从 claude.ai 取回，丢了这个字段，会话就像你在终端里开的一样冒出来。hook 会把字段补回一条旧记录里；补不了时，改为在本机归档。会话照常运行。这依赖 App 现在的做法，更新后可能失效。

## 更换或停用

- 换线程：停掉托管服务，重做第 3 到 7 步。
- 停用：`launchctl bootout gui/$UID/local.muse-bridge.notifier` 和 `launchctl bootout gui/$UID/local.muse-bridge.thread-server`。清空 `notify_session` 就回到监听会话。
- 用自己的规则：写在源码的 `duty/CLAUDE.private.md` 里。安装脚本会改用这个文件，git 会忽略它。
- 日志：`~/.local/share/muse-bridge/state/logs/` 里的 `notifier.log` 和 `thread-server.err.log`。
