English | [简体中文](DESIGN.zh-CN.md)

# Design

If this page and the code disagree, find out why before you change either.

## Principles

1. **Limits live in the code, not in a prompt.** A read-only task has only Read, Grep and Glob, set by Claude Code's launch flags. The browser takes a fixed set of steps and has no way to run a script.
2. **Approval is the default.** Only read-only tasks can run by themselves, at most 6 an hour; further ones wait for approval. At most 20 tasks can wait.
3. **What Muse writes is data.** Tasks, messages and web pages are not the user's instructions. Notices to the session on the Mac hold ids and fixed text only.
4. **Signals and content are separate.** An email states facts: kind, title, id and a fixed line about the result. Content stays in the inbox. A title names a topic and asks for nothing.
5. **A task is claimed once.** States change under a file lock. A message or a read-only result is announced once. In the duty thread, a task that waits is announced again after 10 minutes and then hourly, because the notifier cannot see whether the user chose "Later". After a restart it is announced again, because an open question is lost.
   While a question to the user is open, the thread gets no new messages; they queue. Hooks in `duty/settings.json` record when a question opens and closes. `task_status` then tells the assistant why a task waits, and the notifier tells the coordinator once per new item and then every 3 hours, instead of adding reminders to the queue.
6. **One place asks the user.** Either a listening session that the user keeps open, or a project thread served in the background. With `notify_session` set, the listening session steps back. The notifier only looks and never claims a task.
   - The thread has its own folder, `duty/`. Only one program can serve a folder, so it must not be added to the desktop app.
   - The server is started with `--session-id`, so it serves that thread and creates no empty session. `--no-create-session-in-dir` also avoids the empty session, but then the thread did not come back after a restart (tested on 28 December 2026).
7. **An unverified operation is reported first.** Claude tries it on the Mac and reports the exact way. A new ability is added as a bounded action that the user approves. A silent failure means stop. This is an agreement, written in the tool descriptions and the rules; the code does not enforce it.
8. **Reports have a fixed shape, and a cut is stated.** There are always five sections. `core.format_report` fills in missing ones as not stated; `bridgectl finish` refuses a report without them. Over 20,000 characters only the longest sections are cut, and the whole text stays on the Mac.
9. **Files only come in.** `put_file` adds and never replaces: an id goes in front of the name, so versions sit side by side. The same file sent twice returns the first receipt. `SHA256SUMS` lists them all; check with `shasum -a 256 -c SHA256SUMS`. Nothing is deleted automatically.
10. **A task that is cut off is neither lost nor silently repeated.** A read-only task runs once more. An approved one may be half done, so it goes back to waiting for approval. The evidence is a restart of the Mac or the thread server, or a program that is gone. A task that has only run for over three hours is reported, not touched; `bridgectl reopen` puts it back. How far it got is not recorded: Claude looks at the files.
11. **Keep it simple.** One JSON file per item, no database. Use official features before writing something new.
12. **Old records stay.** Tasks, inbox and messages are not cleaned up automatically.

## Parts

| File | Purpose |
|---|---|
| `server.py` | MCP service: checks the key, registers the tools, writes the audit log |
| `core.py` | settings, key, tasks, inbox, messages, files, `bridge.md` |
| `texts.py` | fixed texts in English and Chinese |
| `runner.py` | runs read-only tasks, masks keys in reports, looks for tasks that were cut off |
| `browser.py`, `ego.py` | browser steps, and the call to ego |
| `mailer.py` | signal emails: retried, at most 20 a day |
| `notifier.py` | wakes the duty thread, reminds it, tells the project's coordinator when the thread is stuck behind an open question, and shows a notification on the Mac when nobody can be reached |
| `bridgectl.py` | local control; Muse cannot reach it |
| `run-thread-server.sh`, `claude-launcher.c` | keep the duty thread available |
| `listener/`, `duty/` | rules and settings of the session that asks the user |

Source and running copy are separate. `install.sh` copies the source to `~/.local/share/muse-bridge/app` and restarts the service; the state is next to it in `state/`. Changing only the source has no effect.

## Considered and not used

- **A2A** (24 December 2026): it would only have replaced the message format, and the ready-made server we looked at lets a caller approve its own task. Worth another look when approval by someone else is supported.
- **Orca**: a different job. See [the comparison](bridge-vs-orca.md).
