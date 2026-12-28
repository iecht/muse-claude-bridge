English | [简体中文](bridge-vs-orca.zh-CN.md)

# This bridge compared with Orca

[Orca](https://github.com/stablyai/orca) is a popular open-source (MIT) desktop app for running many coding agents side by side. This page says how it differs from this bridge, what the bridge took from it, and where the bridge is stronger, weaker or simply has nothing.

**In short:** they solve different problems. Orca helps one person run and supervise many agents that live on their own computers. This bridge lets one assistant that lives in the cloud hand a task to Claude Code on a Mac, with the user deciding what may change. If you want parallel coding agents, use Orca. The bridge is only the better fit for that one narrow path.

**How this was checked:** on 28 December 2026, by reading Orca's documentation and some default settings in its source at commit [`ab01bd9`](https://github.com/stablyai/orca/tree/ab01bd900217f467ba4135a8144888d401e6ae3f), and this repository's code. Orca was not installed or run for this comparison, and it changes quickly. Statements about Orca are what its documentation says, not test results.

## How each one works

| | Orca | This bridge |
|---|---|---|
| Purpose | One place to run, watch and review many coding agents | A narrow door from a cloud assistant to Claude Code on one Mac |
| Who hands out work | You, a coordinator agent, a bot, a schedule or an event | A remote assistant over MCP (built with Meta Muse) |
| Who does it | Claude Code, Codex, Cursor, Gemini, Muse Code and [many other command-line agents][agents] | Claude Code only |
| Unit of work | [Run, Task and Dispatch][orch]; a Dispatch is one attempt at a Task | One task, tried once |
| Isolation | Usually a separate git worktree per task | None between tasks; work happens in the project folder |
| Reports | `worker_done` with `succeeded` or `failed`, a summary and optionally the changed files | `done`, `failed` or `rejected`, with five fixed sections |
| Permission default | Starts agents with their permission prompts bypassed; can be set to Manual | Anything that changes files waits for the user; read-only tasks can be allowed to run alone |
| Way in from outside | [Slack, Discord, GitHub, Linear and webhooks][connectors] pass through Orca Cloud | Your own HTTPS tunnel to a service that listens on 127.0.0.1 and needs a key |
| Platforms | macOS, Windows, Linux, plus a phone app and remote servers (both beta) | macOS, on the author's own setup |

Two names are easy to confuse. The Muse that Orca lists is Muse Code, Meta's command-line agent. This bridge was built for the Muse assistant that runs in the cloud. We found no documented way for that assistant to give Orca a task and collect the result.

## What the bridge took from Orca

One thing directly, and it is recent.

- **A report with fixed parts.** Orca's `worker_done` makes a worker state an outcome and say [what was done, what was found and what remains][contract]. After reading that, the bridge replaced its free-text report with five sections: Summary, Changed, Verified, Not done, Needed from the user. This was added on 28 December 2026. The sections and the code are the bridge's own.

Two other changes came out of the same review, but answer the bridge's own problems rather than copy an Orca feature: `task_status`, because the remote assistant could not see how a task was going, and the notice when a long report is cut.

**Alike, but not taken from Orca.** The task queue, the inbox, claiming a task exactly once, and waiting for the user were all in the first public version on 25 December 2026, before the comparison with Orca on 28 December. Orca is the older project and has similar ideas, but they were not the source here.

No Orca code is included in this repository.

## Where the bridge does better

For this one job, handing work from a cloud assistant to your Mac:

1. **Asking is the default.** A task that changes files waits for the user. Orca [fills in each agent's bypass flag][agents] for new launches, and its [default chat permission is Full access][botsec]. Orca can be switched to Manual or Ask for approval, and then a worker's permission prompt goes to a person by default.
2. **The one who asks cannot approve.** The remote assistant has no tool for approving. In Orca, when a bot asks for approval, [whoever asked it can approve][botsec]. That suits trusted teammates, but not an assistant that sends its own tasks.
3. **Read-only is a hard limit.** An automatic task gets only the Read, Grep and Glob tools through Claude Code's launch flags, confined to the project folder, with common secret files denied. Orca also enforces read-only in places, such as a bot's scheduled look around, but its general permission modes are passed to the agent, and Orca says [none of these settings is a guarantee][botsec].
4. **A small surface for the remote side.** It gets a handful of tools and a list of allowed project names. It can add small text files to one folder, but there is no tool for running commands or scripts. The optional browser takes fixed steps only.
5. **No vendor relay for tasks.** Tasks and reports travel through your own tunnel. The optional signal email does go through a mail service, with the title but not the report. Orca bots can also avoid Orca Cloud, if you use only chat, schedules and Google.
6. **Small enough to read.** The service is about 1,500 lines of Python with one JSON file per task. Orca does far more, so there is far more to trust.

## Where the bridge does worse

1. **One thing at a time, in your real folder.** Automatic tasks run one by one, and approved work changes the project folder directly. Orca's worktrees keep parallel work apart and leave you a branch to review.
2. **Simpler recovery.** A read-only task cut off by a restart runs once more. An approved one goes back to waiting for approval when the Mac restarted or its program is gone; if only the listening session closed, the task is flagged after three hours. There is no record of how far it got, so Claude has to look at the files. Orca tracks each attempt, can retry in the same workspace, and stops an old attempt from completing a newer one.
3. **Being told takes some setup.** Either you keep a listening session open, or you set up a [duty thread](duty-thread.md) that runs in the background and reminds you. The second needs a Project on claude.ai and has only been used on the author's Mac. Orca has desktop and phone notifications built in.
4. **Some rules are only instructions.** The listening Claude session is told to ask before it starts a task, and the browser tool is told to ask before it posts or buys; the code does not enforce either. Orca has limits of this kind too, and [lists which are enforced and which are only told to the bot][botsec].
5. **Automatic reports are not reviewed first.** If you turn on automatic read-only tasks, their reports go to the remote assistant without you seeing them first. Text that looks like a key is masked, but pattern matching can miss some.
6. **No separate sandbox.** Work runs as your own user. Orca is the same here: it says a worktree is not a security sandbox.
7. **Little real-world use.** One author, one setup. Orca has a large user base, frequent releases, an installer and full documentation.

## What the bridge does not have

| Orca has | In the bridge |
|---|---|
| A worker can [ask a question][orch] and carry on with the answer | Not implemented. The remote assistant can only send a new task or a message |
| Task dependencies and decision gates | Not implemented; tasks are independent |
| Parallel workers, nested helpers | Not implemented |
| Stopping a running worker | Not implemented. A waiting task can be rejected |
| Several kinds of agent | Claude Code only |
| Schedules and event triggers | Not implemented |
| Reviewing diffs, commits and pull requests in the app | Not implemented; use your usual tools |
| A phone app and remote servers | Not implemented |
| Uploading files and images | Partly: small text files, from the remote assistant to the Mac only |

Most of these are left out on purpose, to keep the bridge small. The one that would help most is letting Claude Code ask the remote assistant for a missing fact during a task. It would have to be limited to facts, so that an answer never counts as the user's approval.

## What the bridge will not copy

- Bypassing permission prompts by default.
- Letting whoever sent a request approve it.
- Letting a coordinator agent's decision stand in for the user's. Orca's [decision gates][orch] belong to the coordinator. They pause the work, but do not show that a person looked. (Permission prompts are separate: there a person decides, unless the user lets coordinators approve them too.)

These are reasonable choices for a tool you drive yourself. They are the wrong ones when the sender is a remote assistant that reads other people's text.

If something here is wrong or out of date, please open an issue.

[agents]: https://github.com/stablyai/orca/blob/ab01bd900217f467ba4135a8144888d401e6ae3f/docs/site/content/docs/agents/supported.mdx
[orch]: https://github.com/stablyai/orca/blob/ab01bd900217f467ba4135a8144888d401e6ae3f/docs/site/content/docs/cli/orchestration.mdx
[contract]: https://github.com/stablyai/orca/blob/ab01bd900217f467ba4135a8144888d401e6ae3f/docs/site/content/docs/cli/orchestration.mdx#worker-contract
[botsec]: https://github.com/stablyai/orca/blob/ab01bd900217f467ba4135a8144888d401e6ae3f/docs/site/content/docs/bots/security.mdx
[connectors]: https://github.com/stablyai/orca/blob/ab01bd900217f467ba4135a8144888d401e6ae3f/docs/site/content/docs/bots/connectors.mdx
