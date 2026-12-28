[English](README.md) | 简体中文

# muse-claude-bridge

让云端的 AI 助手（开发时用的是 Meta Muse）通过 MCP 给你 Mac 上的 Claude Code 派活，并用受限的方式操作本机浏览器。个人项目，仅在作者自己的 macOS 环境上用过。

## 两个部分

两部分跑在同一个服务里，第二部分依赖第一部分提供通道和鉴权。

### 1. 通信桥（`server.py` `core.py` `runner.py` `mailer.py` `notifier.py` `bridgectl.py` `listener/` `duty/`）

- `dispatch_task` 派任务；改动类任务要在 Mac 上批准，只读任务可配置为自动执行（仅能读项目文件夹）
- `task_status` 查任务进展，只读
- `put_file` 让远端助手把文本文件（.md、.csv、.txt、.json，最大 100 KB）传到 `state/attachments/`，用 SHA-256 核对。只能新增，最多 200 个、合计 20 MB；没有程序会打开或运行它们，也不会自动删除
- 结果和留言进收件箱（`inbox_list` / `inbox_read` / `inbox_ack`）
- 报告固定有五节：Summary（结论）、Changed（改了什么）、Verified（验证了什么）、Not done（没做什么）、Needed from the user（需要用户做什么），`language` 设为 `zh` 时用中文标题。超过 20000 字时会写明已截断和截断位置，在 Mac 上用 `bridgectl result <id>` 看全文
- 任务中断了不会丢：只读任务自动重跑一次；批准过的任务可能只做了一半，会退回等你重新批准。也可以用 `bridgectl reopen <id>` 手动退回
- 可选：有新消息时发一封只当“铃声”的邮件（需要 `agently-cli`）
- `listener/`：你自己开着的 Claude Code 会话，有待批任务时弹窗问你，只读任务做完时报告结果，对方留言时转告你
- 或者用[值班线程](docs/duty-thread.zh-CN.md)：claude.ai 上的项目线程，做同样的事，在后台保持可用，并会提醒
- 服务只监听 127.0.0.1，每个请求都要密钥（只保存哈希）

### 2. 受限浏览器（`browser.py` `ego.py`）

- 建在 [ego lite](https://github.com/CitroLabs/ego-lite) 的 `ego-browser` 之上，需另行安装；本仓库不含它的代码
- 远端只能发固定步骤，不能发脚本；不提供文件、上传、页面脚本、剪贴板和内网地址
- 通用步骤不够用时，可以为某个网站（例如作者用它访问小红书）加自己的受限动作，做法见 [docs/site-actions.zh-CN.md](docs/site-actions.zh-CN.md)；本仓库不附带任何网站专用代码
- 和浏览器插件直接操作相比，用固定动作读原文更准确。见[一次实测示例](docs/bridge-vs-plugin.zh-CN.md)
- 没验证过的写操作先交给 Claude Code，不要直接用通用步骤试。见 [Muse 能做什么、不能做什么](docs/muse-limits.zh-CN.md)
- 默认关闭，在配置里设 `"browser": true` 开启

## 安装

1. `./install.sh`（复制到 `~/.local/share/muse-bridge/`，建虚拟环境，装 LaunchAgent）
2. 编辑 `~/.local/share/muse-bridge/state/config.json`：

```json
{
  "projects": {"my-project": "/absolute/path"},
  "public_hosts": ["your-tunnel-hostname"],
  "board": "/absolute/path/bridge.md",
  "browser": false,
  "auto_read_only": false,
  "default_project": "",
  "language": "zh",
  "user_name": "",
  "notify_session": "",
  "notify_email": ""
}
```

   Muse 没写项目名时用 `default_project`。`language`（`en` 或 `zh`）和 `user_name` 决定报告、通知和邮件的用语。`notify_session` 先留空。

3. 建 `board` 指向的文件，里面要有两个标题：`## Muse → Claude Code` 和 `## Claude Code → Muse`
4. `~/.local/share/muse-bridge/bridgectl new-key`，把密钥填进远端助手的安全字段
5. 用自己的 HTTPS 隧道把 8765 端口提供给远端助手
6. 在 `~/.local/share/muse-bridge/listener/` 开一个 Claude Code 会话做监听，或者设置[值班线程](docs/duty-thread.zh-CN.md)

改完配置后重启：`launchctl kickstart -k gui/$(id -u)/local.muse-bridge.server`

如果项目放在 iCloud 云盘，macOS 可能把部分文件只留在云端。后台服务默认不会下载它们，读取时会报 `EDEADLK`（“Resource deadlock avoided”）。`install.sh` 已设置 `MaterializeDatalessFiles`，允许自动下载。装过旧版的，重新运行一次 `./install.sh` 即可。第一次读取大量云端文件时会比较慢，也会占用本机空间。

## 和 Muse 配合使用之前

先读 [Muse 能做什么、不能做什么](docs/muse-limits.zh-CN.md)，再由你本人把[首次授权](docs/first-authorization.zh-CN.md)转发给 Muse。

## 设计说明

[产品](docs/PRODUCT.zh-CN.md) · [设计](docs/DESIGN.zh-CN.md) · [安全](docs/SECURITY.zh-CN.md)

## 测试

- `python test_bridge.py`：用临时数据测通信桥（加 `zh` 测中文文字）
- `python test_notifier.py`：测通知程序，不会真的发送
- `python test_browser.py`：需要已装好的 ego lite，只访问公开示例页面

## 风险

- `put_file` 传来的文件只检查类型和大小，不检查内容。里面的文字只当数据，不当指令；SHA-256 只说明传输没出错
- 开启浏览器后，远端助手能在 ego 里已登录的网站上读取、点击和填写；“先问用户”只写在工具说明里，程序不强制
- 内网拦截只检查页面地址，不拦页面自己发出的子请求
- 网站专用动作通常会随改版失效，自动操作可能触发风控；是否符合网站条款请自行判断
- 和 Orca 有什么不同、借鉴了什么、哪里更好或更差：[对照](docs/bridge-vs-orca.zh-CN.md)
- 相关标准和同类项目：[A2A](https://github.com/a2aproject/A2A)、[muse-mcp-bridge](https://github.com/alan8983/muse-mcp-bridge)
