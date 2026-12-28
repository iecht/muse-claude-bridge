English | [简体中文](SECURITY.zh-CN.md)

# Security

## What is protected

- Files on the Mac, above all keys and logins.
- Accounts that are signed in inside the ego browser.
- The right to approve: only the user can agree to a task that changes files.
- The bridge's key, and the tasks, reports, messages and logs in `state/`.
- Other devices and services on the user's network.

## Threats and what is in place

| Threat | Protection |
|---|---|
| A stranger connects to the service | It listens on the local address only and is reached through your own HTTPS tunnel. Every request needs the key, and the Host is checked. A private network is safer than a public tunnel |
| The key leaks | Only its SHA-256 is stored and the log never holds it. `bridgectl new-key` replaces it and the old one stops working at once |
| Muse is deceived or wrong and sends a harmful task | The user approves each task that changes files. Only listed projects can be named. Connectors are not used while a task runs: `bridgectl approve` starts Claude Code without them, and the duty thread's settings turn off the claude.ai connectors |
| An automatic task reads or passes on secrets | Reading and search tools only, confined to the project folder. Common key files and `.git` are denied. Text that looks like a key is masked before the report goes out |
| The browser is used to run code or reach the local network | Fixed steps; no scripts, files, uploads or clipboard. Local addresses are refused and checked again after a redirect. Only its own task spaces can be used |
| Text injection | Pages, tasks and messages are treated as data. Text in `bridge.md` is quoted, so it cannot forge headings. Notices hold no text by Muse |
| Harmful files through `put_file` | Files can only be added to one folder; no choice of path, no replacing, deleting, listing or reading. Only UTF-8 text as .md, .csv, .txt or .json, 100 KB each, 200 files and 20 MB in all. The SHA-256 has to match. Files are readable by the user only and not executable, and no program opens them |
| Emails give away content | Kind, title, ids and a fixed line only |

## Known limits

- Clicks and typing in the browser are not approved one by one, and ego may be signed in to your accounts. "Ask before posting, buying or deleting" is an instruction, not something the code enforces. Leave the browser off if you do not need it.
- The check for local addresses is best effort. It looks at page addresses, not at what a page loads by itself.
- Reports of automatic read-only tasks reach Muse without being reviewed first. Masking works by patterns and can miss unusual keys.
- Muse can learn anything in a listed project that is not denied. Do not list a folder with sensitive content.
- Task titles appear in emails, which pass through a mail service. Keep secrets out of titles.
- That only the user can approve is enforced towards Muse, which has no tool for it. The session on the Mac follows its rules when it asks first; the code does not enforce that. The duty thread also keeps the plugins installed on the Mac.
- A file's type and encoding are checked, not its content. The SHA-256 shows that it arrived unchanged, not that it can be trusted.
- The service runs as your own user, without a separate sandbox.

## Lines not to cross when changing it

- No tool that runs scripts or commands, and none that searches conversations.
- A new action that changes an account has a fixed scope, a limit and a log entry, and the user approves it first.
- `put_file` gets no replacing, deleting, choice of path or executable types.
- Do not run it without the key, and do not commit `config.json`, `state/` or keys.

## If something goes wrong

- Stop the service: `launchctl bootout gui/$UID/local.muse-bridge.server`
- Replace the key: `~/.local/share/muse-bridge/bridgectl new-key`, and paste it only into Muse's secure field
- Stop automatic tasks: `~/.local/share/muse-bridge/bridgectl auto off`
- Look at what happened: `~/.local/share/muse-bridge/state/logs/audit.log`

If you find a weakness, please report it through a private security advisory on GitHub if that is available, or open an issue without the details.
