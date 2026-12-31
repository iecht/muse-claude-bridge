"""Local control for the bridge. Run on the Mac; nothing here is reachable by Muse."""
import argparse, fcntl, json, os, re, subprocess, sys, time
from datetime import timezone
from pathlib import Path

import core
import runner


def show(t):
    print(f"{t['id']}  {t['status']}  {t['project']}\n  {t['title']}\n  {t['instructions']}\n  Done when: {t['done_when']}")
    if t.get("interrupted"):
        print(f"  Interrupted {t['interrupted']} time(s): it may be half done. Check what is already there before changing anything.")
    if t["status"] == "running" and t.get("overdue"):
        print("  Marked as running for a long time. If nobody works on it any more, use: bridgectl reopen " + t["id"])
    print()


def approve(a):
    show(core.load("tasks", a.id))
    if input(f"Run this with mode '{a.mode}'? Type yes: ").strip() != "yes":
        return print("Not run; still pending.")
    task = core.claim_task(a.id, "running", pid=os.getpid())  # the pid shows later whether this was cut off
    prompt = (f"The user approved this task, which was written by Muse.\nTitle: {task['title']}\n"
              f"{task['instructions']}\nDone when: {task['done_when']}\nEnd with a short report. Include no secrets.\n{core.REPORT_FORMAT}"
              + ("\nAn earlier attempt was interrupted. First check what is already done; do not do it twice." if task.get("interrupted") else ""))
    outcome, text = "failed", "Interrupted."
    # --strict-mcp-config keeps Muse's tasks away from the user's connectors (Gmail, Drive, ...).
    try:
        r = subprocess.run([core.find_claude(), "-p", "--strict-mcp-config", "--permission-mode", a.mode], input=prompt, text=True,
                           capture_output=True, cwd=core.config()["projects"][task["project"]], timeout=3600)
        outcome = "done" if r.returncode == 0 else "failed"
        text = r.stdout.strip() or r.stderr.strip() or "No output."
    except subprocess.TimeoutExpired:
        text = "Timed out after one hour."
    finally:
        core.end_task(task, outcome)
    print(text)
    if input("\nSend this report to Muse? Type yes: ").strip() != "yes":
        text = "Finished. The user kept the report on the Mac."
    core.report(task, outcome, text)


def reject(a):
    waiting = core.load("tasks", a.id)["status"]
    waiting = waiting if waiting == "queued" else "pending_approval"
    reason = " ".join(runner.redact(a.reason).split())
    core.report(core.claim_task(a.id, "rejected", only=waiting), "rejected",
                "The user rejected this task." + ("\n" + core.T["reason"].format(reason=reason) if reason else ""))


def auto(a):
    if a.state:
        core.save_config({**core.config(), "auto_read_only": a.state == "on"})
    print("Read-only tasks run by themselves:", "on" if core.config()["auto_read_only"] else "off")


def notice(t):
    if "project" not in t:
        return f"Muse left a message: {t['id']}"
    if t.get("tell_user"):
        return f"Muse read-only task finished: {t['id']} in {t['project']}"
    if t["status"] == "running":
        return f"Muse task marked as running for a long time, maybe interrupted: {t['id']} in {t['project']}"
    return f"Muse task waiting for approval: {t['id']} in {t['project']}"


def watch(a):
    """Wait for new tasks that need approval or messages from Muse, print one line each, then exit.

    The Claude session runs this in the background and is woken when it exits. Titles are left out: Muse wrote them.
    With --hook it is an asyncRewake hook: exit code 2 wakes the session, and only one copy waits at a time.
    When a project thread does this job ("notify_session" in config.json), it leaves at once. With --pending, waiting tasks and unread results are reported again first, because a
    question that was open when the listener stopped is lost."""
    out = sys.stdout
    if a.hook:
        if core.config()["notify_session"] and not os.environ.get("MUSE_LISTENER"):
            return
        out = sys.stderr
        core.ensure_dirs()
        lock = open(core.HOME / "listener.lock", "w")
        for _ in range(20):  # after a crash, the old session's copy holds the lock for a few seconds more
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(1)
        else:
            return
    parent = os.getppid()
    again = [t for t in core.items("tasks") if core.needs_user(t) or t.get("tell_user")] if a.pending else []
    while os.getppid() == parent:  # an orphan would use up announcements that nobody hears
        fresh = core.unannounced()
        fresh, again = again + [t for t in fresh if t["id"] not in {o["id"] for o in again}], []
        for t in fresh:
            print(notice(t), file=out, flush=True)
        if fresh:
            if a.hook:
                sys.exit(2)
            return
        time.sleep(3)


def messages(a):
    """Show Muse's messages: one by id, or the latest five."""
    for m in [core.load("messages", a.id)] if a.id else core.items("messages")[-5:]:
        print(f"{m['id']}  {m['created']}\n  {m['title']}\n  {m['body']}\n")


def result(a):
    """Show one task and its full report, also when Muse got a shortened one. Reading it ends the reminder after a restart."""
    with core.locked():
        task = core.load("tasks", a.id)
        if task.pop("tell_user", None):
            core.save("tasks", task)
    show(task)
    whole = core.HOME / "reports" / f"{a.id}.md"
    if whole.exists():
        return print("--- Full report (Muse got a shortened copy) ---\n" + whole.read_text(encoding="utf-8"))
    found = [i["body"] for i in core.items("inbox") if i.get("task_id") == a.id]
    print("--- Report ---\n" + ("\n\n".join(found) or "No report yet."))


def claim(a):
    """Mark a task the user approved in the listening session as running."""
    show(core.claim_task(a.id, "running"))


def reopen(a):
    """Put back a task whose session was cut off. It waits for approval again."""
    show(core.reopen(a.id))


def finish(a):
    task = core.load("tasks", a.id)
    if task["status"] != "running":
        sys.exit(f"task is {task['status']}, not running")
    with open(a.report, encoding="utf-8", errors="replace") as f:
        text = runner.redact(f.read().strip())
    missing = [s for s, body in core.sections(text).items() if not body]
    if missing:
        sys.exit(f"Not sent; the task is still running. Missing in the report: {', '.join(missing)}\n{core.REPORT_FORMAT}")
    runner.finish(task, a.outcome, text)


def as_background(transcript):
    """Make sure the start of the transcript says that no person runs this session in a terminal. True if it does.

    The desktop app leaves sessions with the entrypoint "sdk-cli" out of its sidebar, and this one has it. But after a
    restart the older rows come back from claude.ai without that field, and the app looks only at the first 50 rows.
    So it is put back in one old row, in place of the request id: the same length, because Claude Code is still
    adding rows to the file."""
    with open(transcript, "r+b") as f:
        rows, at = [], 0
        for row in f.read(1_000_000).split(b"\n")[:50]:
            rows.append((at, row))
            at += len(row) + 1
        if any(re.search(rb'"entrypoint":"sdk-cli"', row) for _, row in rows):
            return True
        for at, row in rows:
            m = re.search(rb'"requestId":"\w{12,}"', row)
            if not m:
                continue
            new = row[:m.start()] + b'"entrypoint":"sdk-cli"'.ljust(len(m[0])) + row[m.end():]
            try:
                old = json.loads(row)
                fits = old.pop("requestId", None) and json.loads(new) == {**old, "entrypoint": "sdk-cli"}
            except ValueError:
                continue
            if fits:
                f.seek(at)
                f.write(new)
                return True
    return False


def hide(transcript):
    """Keep this session out of the desktop app's sidebar on this Mac. It keeps running and still gets messages.

    If its background mark cannot be restored, archive it as the app does. That lasts until the user writes in the
    thread, so the hooks repeat it. The copy on claude.ai is not touched."""
    if as_background(transcript):
        return
    folder = transcript.with_suffix("")
    folder.mkdir(mode=0o700, exist_ok=True)
    at = core.now().astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    core.write_private(folder / "archived.json", json.dumps({"archived": True, "at": at, "by": "sdk"}))


def question(a):
    """Called by the hooks in duty/settings.json. Must never disturb the session, so every error is swallowed."""
    try:
        event = {}
        try:
            event = json.load(sys.stdin)
        finally:
            if a.state == "open":
                core.question_opened(json.dumps(event.get("tool_input", {}), ensure_ascii=False))
            else:
                core.question_closed()
        if core.config()["hide_duty_session"]:
            hide(Path(event["transcript_path"]))
    except Exception as e:
        print(f"question: {type(e).__name__}", file=sys.stderr)


def new_key(a):
    subprocess.run(["/usr/bin/pbcopy"], input=core.new_key(), text=True, check=True)
    print("New key copied to the clipboard. The old key no longer works. Paste it only into Muse's secure field.")


def main():
    p = argparse.ArgumentParser(prog="bridgectl")
    s = p.add_subparsers(required=True)
    s.add_parser("tasks", help="list tasks").set_defaults(f=lambda a: [show(t) for t in core.items("tasks")])
    x = s.add_parser("approve", help="review and run a task")
    x.add_argument("id")
    x.add_argument("--mode", choices=["plan", "acceptEdits"], default="plan", help="plan is read-only (default)")
    x.set_defaults(f=approve)
    x = s.add_parser("reject", help="reject a task"); x.add_argument("id")
    x.add_argument("--reason", default="", help="the user's reason, which is sent to Muse"); x.set_defaults(f=reject)
    x = s.add_parser("send", help="leave a message in Muse's inbox; an email with its id and title follows; the title names the topic, never a request"); x.add_argument("title"); x.add_argument("body")
    x.set_defaults(f=lambda a: print(core.post(a.title, a.body, mail=True)["id"]))
    x = s.add_parser("auto", help="let read-only tasks run without approval")
    x.add_argument("state", nargs="?", choices=["on", "off"]); x.set_defaults(f=auto)
    x = s.add_parser("watch", help="wait for new tasks or messages, then exit")
    x.add_argument("--hook", action="store_true", help="run as an asyncRewake hook")
    x.add_argument("--pending", action="store_true", help="first report again what still waits for approval or has not been read"); x.set_defaults(f=watch)
    x = s.add_parser("messages", help="show messages Muse left"); x.add_argument("id", nargs="?"); x.set_defaults(f=messages)
    x = s.add_parser("result", help="show a task and its full report"); x.add_argument("id"); x.set_defaults(f=result)
    x = s.add_parser("claim", help="mark an approved task as running"); x.add_argument("id"); x.set_defaults(f=claim)
    x = s.add_parser("reopen", help="put a claimed task that was cut off back to waiting for approval"); x.add_argument("id"); x.set_defaults(f=reopen)
    x = s.add_parser("finish", help="send the result of a claimed task to Muse")
    x.add_argument("id"); x.add_argument("outcome", choices=["done", "failed"]); x.add_argument("report"); x.set_defaults(f=finish)
    x = s.add_parser("question", help="for the hooks in duty/settings.json: a question to the user opened or closed")
    x.add_argument("state", choices=["open", "closed"]); x.set_defaults(f=question)
    s.add_parser("new-key", help="create a key and copy it").set_defaults(f=new_key)
    a = p.parse_args()
    try:
        a.f(a)
    except core.BridgeError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
