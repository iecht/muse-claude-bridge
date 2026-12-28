English | [简体中文](README.zh-CN.md)

# muse-claude-bridge

Let a cloud AI assistant (built with Meta Muse) hand work to Claude Code on your Mac over MCP, and use your local browser in a restricted way. A personal project, only used on the author's own macOS setup.

## Two parts

Both run in one service. The second relies on the first for its connection and authentication.

### 1. The bridge (`server.py` `core.py` `runner.py` `mailer.py` `notifier.py` `bridgectl.py` `listener/` `duty/`)

- `dispatch_task` queues a task. Tasks that change things wait for your approval on the Mac. Read-only tasks can be set to run by themselves (they can only read the project folder)
- `task_status` shows how far a task is, read-only
- `put_file` lets the remote assistant send a text file (.md, .csv, .txt or .json, up to 100 KB) to `state/attachments/`, checked with SHA-256. It can only add files, up to 200 files and 20 MB in all; nothing opens or runs them, and nothing deletes them for you
- Results and messages land in an inbox (`inbox_list` / `inbox_read` / `inbox_ack`)
- Reports always have the same five sections: Summary, Changed, Verified, Not done, Needed from the user. A report over 20,000 characters says that it was cut and where; `bridgectl result <id>` shows the whole one on the Mac
- A task that is cut off is not lost: a read-only one runs once more, an approved one goes back to waiting for your approval, because it may be half done. `bridgectl reopen <id>` does this by hand
- Optional: a short email that only acts as a doorbell when something new arrives (needs `agently-cli`)
- `listener/`: a Claude Code session that you keep open. It asks you when a task is waiting, reports read-only tasks that have finished, and passes on messages
- Or a [duty thread](docs/duty-thread.md): a project thread on claude.ai that does the same, kept available in the background, with reminders
- The service listens on 127.0.0.1 only, and every request needs a key (only its hash is stored)

### 2. The restricted browser (`browser.py` `ego.py`)

- Built on `ego-browser` from [ego lite](https://github.com/CitroLabs/ego-lite), which you install yourself. None of its code is in this repository
- The remote side sends fixed steps, never scripts. No files, uploads, page scripts, clipboard or local-network addresses
- When the generic steps are not enough, you can add your own restricted actions for one site (the author uses this to access Xiaohongshu). See [docs/site-actions.md](docs/site-actions.md). No site-specific code is included
- Compared with a browser plugin driving the page directly, reading through fixed actions has been more exact. See [one measured example](docs/bridge-vs-plugin.md)
- A write that has not been verified goes to Claude Code first, not straight to the generic steps. See [what Muse can and cannot do](docs/muse-limits.md)
- Off by default. Set `"browser": true` to turn it on

## Install

1. `./install.sh` (copies to `~/.local/share/muse-bridge/`, creates a virtual environment, installs a LaunchAgent)
2. Edit `~/.local/share/muse-bridge/state/config.json`:

```json
{
  "projects": {"my-project": "/absolute/path"},
  "public_hosts": ["your-tunnel-hostname"],
  "board": "/absolute/path/bridge.md",
  "browser": false,
  "auto_read_only": false,
  "default_project": "",
  "language": "en",
  "user_name": "",
  "notify_session": "",
  "notify_email": ""
}
```

   `default_project` is used when the assistant names no project. `language` (`en` or `zh`) and `user_name` set the wording of reports, notices and emails. Leave `notify_session` empty for now.

3. Create the file that `board` points to, with two headings: `## Muse → Claude Code` and `## Claude Code → Muse`
4. Run `~/.local/share/muse-bridge/bridgectl new-key` and paste the key into the remote assistant's secure field
5. Expose port 8765 to the remote assistant through your own HTTPS tunnel
6. Open a Claude Code session in `~/.local/share/muse-bridge/listener/` to listen for tasks, or set up a [duty thread](docs/duty-thread.md)

Restart after changing the config: `launchctl kickstart -k gui/$(id -u)/local.muse-bridge.server`

If your projects are in iCloud Drive, macOS may keep some files only in the cloud. Background services do not download them by default, and reading one fails with `EDEADLK` ("Resource deadlock avoided"). `install.sh` sets `MaterializeDatalessFiles` to allow the download. If you installed an earlier version, run `./install.sh` again. The first read of many offloaded files can be slow and uses local disk space.

## Before you use it with Muse

Read [what Muse can and cannot do](docs/muse-limits.md), then forward the [first authorization](docs/first-authorization.md) to Muse yourself.

## How it is meant to work

[Product](docs/PRODUCT.md) · [Design](docs/DESIGN.md) · [Security](docs/SECURITY.md)

## Tests

- `python test_bridge.py`: tests the bridge with throwaway data (add `zh` for the Chinese texts)
- `python test_notifier.py`: tests the notifier; nothing is sent
- `python test_browser.py`: needs ego lite installed; visits public example pages only

## Risks

- Files sent with `put_file` are checked for type and size, not for what they say. Treat the text as data, not as instructions; the SHA-256 only shows that it arrived unchanged
- With the browser on, the remote assistant can read, click and type on any site that is signed in inside ego. "Ask the user first" is only written in the tool description; the code does not enforce it
- The local-network block checks page addresses, not the requests a page makes itself
- Site-specific actions tend to break when a site changes, and automation may trigger its abuse controls. Check the site's terms yourself
- How this bridge differs from Orca, what it took from it, and where it is better or worse: [comparison](docs/bridge-vs-orca.md)
- Related standard and projects: [A2A](https://github.com/a2aproject/A2A), [muse-mcp-bridge](https://github.com/alan8983/muse-mcp-bridge)
