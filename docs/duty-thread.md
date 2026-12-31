English | [简体中文](duty-thread.zh-CN.md)

# A duty thread that is always there

The listening session in `listener/` works only while you keep it open. If you use Projects on claude.ai, a project thread can do the job instead: a service keeps it available on the Mac, and `notifier.py` wakes it when something arrives.

This has only been used on the author's own Mac. It depends on Claude Code features that may change (checked with version 2.1.358).

## What runs

- **Thread server** (`run-thread-server.sh`): runs `claude remote-control` for one thread, inside `screen`, started by launchd. If the thread's process ends, launchd brings both back in about a minute.
- **Notifier** (`notifier.py`): sends the thread a message with ids only, never with Muse's text. It reminds the thread after 10 minutes and then hourly while a task waits. If it cannot reach the thread, it shows a notification on the Mac.
- **Launcher** (`claude-launcher.c`): a small program that only starts Claude Code signed by Anthropic, and only in this mode. macOS ties file permissions to a program's path, and each Claude Code version has a new path; the launcher's path stays the same.

## Set it up

You need Claude Code at `~/.local/bin/claude`, signed in to claude.ai, and the Xcode command line tools (`xcode-select --install`).

1. Run `./install.sh`. It also copies the thread's rules to `~/.local/share/muse-bridge/duty/`.
2. Run `cd ~/.local/share/muse-bridge/duty && claude`, trust the folder, and leave with `/exit`. Do not add this folder to the desktop app: only one program can serve a folder.
3. In the same folder run `claude remote-control` and leave it open.
4. In your project on claude.ai, start a thread that works in this folder on the Mac. Send it one message and check that it answers.
5. Find the session id: open the thread's session on claude.ai/code and look at the address. It ends in `session_...`; write it as `cse_...`, with the same characters after the underscore.
6. Put it in `~/.local/share/muse-bridge/state/config.json` as `"notify_session": "cse_..."`.
7. Stop the command from step 3, then run `./install.sh` and `./install-thread-server.sh`.
8. Try it: let the assistant leave a message, and see whether the thread tells you.

The session in `listener/` stops listening once `notify_session` is set, so nothing is handled twice.

## Two optional settings

Both go in `state/config.json`.

- `"notify_coordinator": "cse_..."`: the project's coordinating session. While the thread waits for an answer from you, nothing else reaches it. With this set, the coordinator is told that something is queued.
- `"hide_duty_session": true`: keeps the session out of the desktop app's sidebar on this Mac. The app hides background sessions by a field at the start of their history file. After a restart that history comes back from claude.ai without the field, so the session shows up as if you had opened it in a terminal. The hooks put the field back in one old row. If that is not possible, they archive the session on this Mac instead. The session keeps running. This relies on how the app works today, so an update may change it.

## Change or stop it

- Another thread: stop the thread server, repeat steps 3 to 7.
- Stop: `launchctl bootout gui/$UID/local.muse-bridge.notifier` and `launchctl bootout gui/$UID/local.muse-bridge.thread-server`. Clear `notify_session` to go back to the listening session.
- Your own rules: put them in `duty/CLAUDE.private.md` next to the source. The install scripts then use that file, and git ignores it.
- Logs: `notifier.log` and `thread-server.err.log` in `~/.local/share/muse-bridge/state/logs/`.
