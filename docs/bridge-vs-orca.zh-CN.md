[English](bridge-vs-orca.md) | 简体中文

# 本 bridge 与 Orca 的对照

[Orca](https://github.com/stablyai/orca) 是一个很受欢迎的开源桌面应用（MIT 协议），用来同时运行多个编程代理。本文说明它和本 bridge 有什么不同，bridge 借鉴了什么，哪里做得更好、哪里更差、哪些没有实现。

**结论：** 两者解决的问题不同。Orca 帮一个人运行和监督自己电脑上的多个代理；本 bridge 让一个住在云端的助手把任务交给 Mac 上的 Claude Code，改什么由用户决定。想并行使用多个编程代理，请用 Orca。bridge 只在自己这条很窄的路上更合适。

**怎么核对的：** 2026 年 12 月 28 日，阅读了 Orca 在提交 [`ab01bd9`](https://github.com/stablyai/orca/tree/ab01bd900217f467ba4135a8144888d401e6ae3f) 的文档和源码里的部分默认设置，以及本仓库的代码。没有为这次对照安装或运行 Orca，而且它更新很快。文中关于 Orca 的说法来自它的文档，不是实测结果。

## 各自怎么工作

| | Orca | 本 bridge |
|---|---|---|
| 用途 | 在一个地方运行、查看和审查多个编程代理 | 从云端助手到一台 Mac 上 Claude Code 的一扇窄门 |
| 谁派活 | 你、协调者代理、bot、定时或事件 | 远端助手，通过 MCP（开发时用的是 Meta Muse） |
| 谁干活 | Claude Code、Codex、Cursor、Gemini、Muse Code 等[多种命令行代理][agents] | 只有 Claude Code |
| 工作单位 | [Run、Task、Dispatch][orch]，一个 Dispatch 是某个 Task 的一次尝试 | 一个任务，只执行一次 |
| 隔离 | 通常每个任务用单独的 git worktree | 任务之间不隔离，直接在项目文件夹里做 |
| 报告 | `worker_done`：`succeeded` 或 `failed`，附摘要，可列改动文件 | `done`、`failed` 或 `rejected`，附固定五节 |
| 默认权限 | 启动代理时默认跳过权限确认，可改成 Manual | 改文件的任务都要等用户批准；只读任务可以设为自动执行 |
| 外部入口 | [Slack、Discord、GitHub、Linear 和 webhook][connectors] 经过 Orca Cloud | 你自己的 HTTPS 隧道；服务只监听 127.0.0.1，并且要密钥 |
| 平台 | macOS、Windows、Linux，另有手机应用和远程服务器（都是 beta） | macOS，仅在作者自己的环境上用过 |

有两个名字容易混淆：Orca 列出的 Muse 是 Meta 的命令行代理 Muse Code；本 bridge 面向的是运行在云端的 Muse 助手。我们没有找到让这个云端助手给 Orca 派任务并取回结果的官方说明。

## bridge 从 Orca 借鉴了什么

直接借鉴的只有一项，而且是最近才加的。

- **报告有固定的组成部分。** Orca 的 `worker_done` 要求工人写明结果，并说清[做了什么、发现了什么、还剩什么][contract]。看过之后，bridge 把自由格式的报告改成了固定五节：Summary（结论）、Changed（改了什么）、Verified（验证了什么）、Not done（没做什么）、Needed from the user（需要用户做什么）。这是 2026 年 12 月 28 日加的，具体分节和代码是 bridge 自己的。

同一次对照还带来另外两处改动，但它们解决的是 bridge 自己的问题，不是照搬 Orca 的功能：`task_status`（以前远端助手看不到任务进展），以及长报告被截断时的提示。

**相似，但不是从 Orca 来的。** 任务队列、收件箱、一个任务只被领取一次、等用户批准，在 2026 年 12 月 25 日的第一个公开版本里就有了，早于 12 月 28 日和 Orca 的对照。Orca 建立得更早，也有类似的想法，但不是这里的来源。

本仓库不含 Orca 的代码。

## bridge 做得更好的地方

只就“云端助手把活交给你的 Mac”这一件事而言：

1. **默认先问。** 改文件的任务要等用户批准。Orca 新启动代理时[默认带上跳过权限的参数][agents]，[聊天的默认权限是 Full access][botsec]。Orca 也可以改成 Manual 或 Ask for approval，这时工人的权限请求默认由真人决定。
2. **派活的一方不能批准。** 远端助手没有批准任务的工具。Orca 的 bot 请求批准时，[谁提的要求，谁就能批准][botsec]。这适合可信的同事，不适合自己派活的助手。
3. **只读是硬限制。** 自动任务只有 Read、Grep、Glob 三个工具，由 Claude Code 的启动参数限定，只能读项目文件夹，常见的密钥文件拒读。Orca 在一些地方也强制只读，例如 bot 的定时巡查；但一般的权限模式是交给代理执行的，Orca 自己说明[这些设置都不是保证][botsec]。
4. **给远端的入口很小。** 只有几个工具和一份项目白名单，可以往一个固定文件夹新增小的文本文件，但没有运行命令或脚本的工具；可选的浏览器只接受固定步骤。
5. **任务不经过厂商中转。** 任务和报告走你自己的隧道。可选的信号邮件会经过邮件服务，带标题，不带报告正文。Orca 的 bot 如果只用聊天、定时和 Google，也可以不经过 Orca Cloud。
6. **小到可以读完。** 服务约 1500 行 Python，每个任务一个 JSON 文件。Orca 的功能多得多，需要信任的代码也多得多。

## bridge 做得更差的地方

1. **一次只做一件，而且直接改真实文件夹。** 自动任务逐个执行，批准后的改动直接落在项目文件夹里。Orca 用 worktree 隔开并行的工作，并留下可以审查的分支。
2. **恢复方式更简单。** 只读任务被重启打断会自动重跑一次。批准过的任务，如果 Mac 重启过或执行它的程序已不在，会退回等待批准；如果只是监听会话关了，要满三小时才会提醒。它不记录做到哪一步，要由 Claude 看文件判断。Orca 会记录每次尝试，可以在原来的工作区重试，也会防止旧的尝试把新的标成完成。
3. **要收到提醒，得先设置。** 要么自己开着一个监听会话，要么设置[值班线程](duty-thread.zh-CN.md)，让它在后台运行并提醒你。后者需要 claude.ai 的 Project，而且只在作者的 Mac 上用过。Orca 自带桌面和手机通知。
4. **有些规则只是说明。** 监听会话被要求先问用户再开始任务，浏览器工具被要求发布或购买前先问，但程序都不强制。Orca 也有这类限制，并且[列明了哪些是强制的、哪些只是告诉 bot 的][botsec]。
5. **自动任务的报告不经过事先审阅。** 如果开启只读任务自动执行，报告会直接发给远端助手，你不会先看到。像密钥的文字会被遮盖，但靠规则匹配，可能有漏。
6. **没有单独的沙箱。** 任务以你自己的用户身份运行。这一点 Orca 也一样，它说明 worktree 不是安全沙箱。
7. **实际使用很少。** 只有一位作者、一套环境。Orca 有大量用户、频繁的更新、安装程序和完整的文档。

## bridge 没有实现的

| Orca 有 | bridge 的情况 |
|---|---|
| 工人可以[中途提问][orch]，得到答复后继续 | 没有实现。远端助手只能另派任务或留言 |
| 任务依赖和决策门 | 没有实现，任务互相独立 |
| 并行的工人、工人再带帮手 | 没有实现 |
| 停止运行中的工人 | 没有实现。还在等待的任务可以拒绝 |
| 多种代理 | 只有 Claude Code |
| 定时和事件触发 | 没有实现 |
| 在应用里审查改动、提交和 PR | 没有实现，用你平时的工具 |
| 手机应用和远程服务器 | 没有实现 |
| 上传文件和图片 | 部分实现：只能由远端助手向 Mac 传小的文本文件 |

其中大部分是有意不做，为了让 bridge 保持小。最值得补的是让 Claude Code 在任务中途向远端助手询问缺少的事实。它必须只限于事实，回答不能当作用户的批准。

## bridge 不打算照搬的

- 默认跳过权限确认。
- 让提出请求的一方自己批准。
- 用协调者代理的决定代替用户的决定。Orca 的[决策门][orch]归协调者所有，能让工作停下来，但不表示有真人看过。（权限请求是另一回事：默认由真人决定，除非用户允许协调者也能批准。）

对一个由你自己操作的工具，这些选择是合理的；但当派活的是一个会读到别人文字的远端助手时，就不合适了。

如果发现错误或过时的内容，欢迎提 issue。

[agents]: https://github.com/stablyai/orca/blob/ab01bd900217f467ba4135a8144888d401e6ae3f/docs/site/content/docs/agents/supported.mdx
[orch]: https://github.com/stablyai/orca/blob/ab01bd900217f467ba4135a8144888d401e6ae3f/docs/site/content/docs/cli/orchestration.mdx
[contract]: https://github.com/stablyai/orca/blob/ab01bd900217f467ba4135a8144888d401e6ae3f/docs/site/content/docs/cli/orchestration.mdx#worker-contract
[botsec]: https://github.com/stablyai/orca/blob/ab01bd900217f467ba4135a8144888d401e6ae3f/docs/site/content/docs/bots/security.mdx
[connectors]: https://github.com/stablyai/orca/blob/ab01bd900217f467ba4135a8144888d401e6ae3f/docs/site/content/docs/bots/connectors.mdx
