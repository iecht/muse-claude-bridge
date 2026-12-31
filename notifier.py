"""Wake the project thread that looks after Muse's tasks. Runs as its own login service.

The thread is a Claude session in the duty folder, served by `claude remote-control` (run-thread-server.sh).
If the thread's process ends, that server ends too and launchd brings both back within about a minute.
This program only reads the state: it never claims a task and never touches announced.json. Sending uses the
documented command `claude -p --cloud <session-id>`, which queues one message and starts no other model.

The notice holds only ids and fixed text. Titles and bodies are left out: Muse wrote them."""
import json, re, subprocess, sys, time
from datetime import datetime
from pathlib import Path

import core

CLAUDE = Path.home() / ".local/bin/claude"
SESSION_RE = re.compile(r"^(session|cse)_[A-Za-z0-9]{10,60}$")
POLL = 5
RETRY = (30, 120, 600, 1800)  # seconds between attempts; the last one repeats
STABLE = 90                   # seconds the thread server must be up before a restart counts
ALERT_AFTER = 3               # failed attempts before a notification on the Mac
REMIND_AFTER = 600            # seconds a task may wait for approval before the first reminder
REPEAT = 3600                 # seconds between repeated reminders and notifications
BLOCK_GRACE = 180             # seconds a question may be open before the coordinating session hears what waits behind it
BLOCK_REPEAT = 3 * 3600       # seconds before it hears the same again
SERVER_CHECK = 60             # seconds between looks at the thread server
SERVER_GRACE = 300            # seconds the thread server may be unstable before a notification
SERVER = "local.muse-bridge.thread-server"


def seen_path():
    return core.HOME / "cloud_announced.json"


def load_seen():
    """On the first run, everything that is already there counts as seen."""
    p = seen_path()
    if p.exists():
        return set(json.loads(p.read_text()))
    seen = {i["id"] for i in core.items("tasks") + core.items("messages")}
    save_seen(seen)
    return seen


def save_seen(seen):
    core.write_private(seen_path(), json.dumps(sorted(seen)))


def state_path():
    return core.HOME / "notifier_state.json"


def load_state():
    """When to remind and when the Mac was last notified, kept so that a restart does not repeat notifications.
    tasks: id -> time of the next reminder. blocked: what the coordinating session was last told, and when. server: time of the last notification. send: the same for a sending
    failure, and whether it was about an archived thread. A lost file is safe: every wait starts over."""
    try:
        old = json.loads(state_path().read_text())
        return {"tasks": {i: float(t) for i, t in old["tasks"].items()}, "server": float(old["server"]),
                "send": {"at": float(old["send"]["at"]), "archived": bool(old["send"]["archived"])},
                "blocked": {"at": float(old.get("blocked", {}).get("at", 0)), "ids": list(old.get("blocked", {}).get("ids", []))}}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"tasks": {}, "server": 0.0, "send": {"at": 0.0, "archived": False}, "blocked": {"at": 0.0, "ids": []}}


def save_state(state):
    core.write_private(state_path(), json.dumps(state))


def fresh(seen):
    return [i for i in core.waiting() if i["id"] not in seen]


def restarted(handled):
    """Return when the thread server last started, once it has stayed up for a while; else what was handled before."""
    try:
        started = (core.HOME / "thread-server.started").stat().st_mtime
    except FileNotFoundError:
        return handled
    return started if time.time() - started > STABLE else handled


def server_stable():
    """True or False for the thread server; None when it is not installed or launchd does not answer."""
    try:
        age = time.time() - (core.HOME / "thread-server.started").stat().st_mtime
        r = subprocess.run(["/bin/launchctl", "list", SERVER], text=True, capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode:
        return None  # not loaded: somebody stopped it on purpose
    return '"PID"' in r.stdout and age > STABLE


def due_tasks(state):
    """Return the ids of tasks that have waited too long for approval or may have been cut off, and plan the next reminder of each."""
    now = time.time()
    open_ids = [t["id"] for t in core.items("tasks") if core.needs_user(t)]
    plan = {i: state["tasks"].get(i, now + REMIND_AFTER) for i in open_ids}
    due = [i for i in open_ids if plan[i] <= now]
    plan.update({i: now + REPEAT for i in due})
    if plan != state["tasks"]:
        state["tasks"] = plan
        save_state(state)
    return due


def compose(new, again=()):
    t = core.T
    lines = [t["notice"]]
    for i in new:
        name = ("n_message" if "project" not in i else "n_finished" if i.get("tell_user") else "n_overdue" if i["status"] == "running"
                else "n_interrupted" if i.get("interrupted") else "n_again" if i["id"] in again else "n_waiting")
        lines.append(t[name].format(id=i["id"], project=i.get("project"), hours=core.OVERDUE // 3600))
    if any(i["id"] in again for i in new):  # reminders can queue up behind an open question
        lines.append(t["n_later"].format(time=f"{core.now():%m-%d %H:%M}"))
    lines.append(t["n_rules"])
    return "\n".join(lines)


def behind(since):
    """What arrived behind a question that has been open since then, and so has not reached the user."""
    stamp = datetime.fromtimestamp(since, core.JST).isoformat(timespec="seconds")
    return [i for i in core.waiting()
            if (not core.asked_at(i["id"]) if i.get("status") == "pending_approval"
                else i.get("status") != "running" and (i.get("finished") or i["created"]) > stamp)]


def tell_blocked(state, since):
    """Tell the coordinating session what waits behind an open question: once for each new item, then every few hours."""
    now, told = time.time(), state["blocked"]
    if now - since < BLOCK_GRACE:
        return
    waiting = behind(since)
    ids = [i["id"] for i in waiting]
    if not ids or (set(ids) <= set(told["ids"]) and now - told["at"] < BLOCK_REPEAT):
        return
    t = core.T
    text = "\n".join([t["n_blocked"].format(time=f"{datetime.fromtimestamp(since, core.JST):%m-%d %H:%M}"),
                      *[t["n_message" if "project" not in i else "n_finished" if i.get("tell_user") else "n_waiting"]
                        .format(id=i["id"], project=i.get("project")) for i in waiting], t["n_blocked_do"]])
    error = send(text, "notify_coordinator")
    log(f"blocked {' '.join(ids)}: {error or 'told the coordinating session'}")
    if error:  # no such session, or it cannot be reached: say so on the Mac, or nobody would know
        alert(t["a_blocked"])
    state["blocked"] = {"at": now, "ids": ids}
    save_state(state)


def send(text, to="notify_session"):
    """Return an empty string on success, else a short reason."""
    session = core.config().get(to, "")
    if not SESSION_RE.match(session):
        return f"{to} is not set in config.json"
    try:
        r = subprocess.run([str(CLAUDE), "-p", "--cloud", session, "--output-format", "json"], input=text,
                           text=True, capture_output=True, timeout=120, cwd=core.HOME)
    except (OSError, subprocess.TimeoutExpired) as e:
        return type(e).__name__
    try:
        out = json.loads(r.stdout)
    except ValueError:
        out = {}
    if r.returncode == 0 and out.get("ok"):
        return ""
    return str(out.get("error") or r.stderr.strip() or f"exit code {r.returncode}")[:300]


def alert(text, title=core.T["a_title"]):
    """Notify on the Mac itself, only for faults that keep the thread from being told. A click on it opens Script Editor."""
    log(f"mac notification: {text}")
    script = "on run argv\ndisplay notification (item 1 of argv) with title (item 2 of argv)\nend run"
    try:
        r = subprocess.run(["/usr/bin/osascript", "-e", script, text, title], text=True, capture_output=True, timeout=30)
        if r.returncode:
            log(f"mac notification failed: {r.stderr.strip()[:200]}")
    except (OSError, subprocess.TimeoutExpired) as e:
        log(f"mac notification failed: {type(e).__name__}")


def session():
    try:
        return core.config().get("notify_session", "")
    except (OSError, ValueError):  # config.json is being edited
        return None


def log(text):
    print(f"{core.now():%Y-%m-%d %H:%M:%S} {text}", file=sys.stderr, flush=True)


def main():
    seen, state = load_seen(), load_state()
    failures, next_try, tried = 0, 0.0, None
    again = set()  # tasks that were sent before and are being sent again as a reminder
    started = restarted(None)
    stable_at, next_check = time.time(), 0.0
    was_open = False
    log("started")
    while True:
        now = time.time()
        if restarted(started) != started:  # a question that was open when the server stopped is lost, so ask again
            started = restarted(started)
            seen -= {t["id"] for t in core.items("tasks") if t["status"] == "pending_approval"}

        since = core.open_question()
        if since:
            tell_blocked(state, since)
        elif state["blocked"]["ids"] or was_open:  # answered: the thread now reads what queued up, so do not remind at once
            state["blocked"] = {"at": 0.0, "ids": []}
            state["tasks"] = {i: max(t, now + REMIND_AFTER) for i, t in state["tasks"].items()}
            save_state(state)
        was_open = bool(since)

        due = [] if since else due_tasks(state)  # reminders would only pile up behind the question
        if due:
            again |= set(due) & seen
            seen -= set(due)  # the thread is told again; no Mac notification, which would only repeat it

        if now >= next_check:
            if now - next_check > SERVER_GRACE:  # the Mac was asleep, or this program has just started
                stable_at = now
            next_check = now + SERVER_CHECK
            if server_stable() is not False:
                stable_at = now
            elif now - stable_at >= SERVER_GRACE and now - state["server"] >= REPEAT:
                state["server"] = now
                save_state(state)
                alert(core.T["a_server"])

        new = fresh(seen)
        if failures and session() not in (tried, None):  # the thread was replaced: do not wait for the next attempt
            failures, next_try = 0, 0.0
            state["send"] = {"at": 0.0, "archived": False}
            save_state(state)
        if not new:
            failures, next_try = 0, 0.0
            if state["send"]["at"]:
                state["send"] = {"at": 0.0, "archived": False}
                save_state(state)
        elif now >= next_try:
            ids = " ".join(i["id"] for i in new)
            tried = session()
            error = send(compose(new, again))
            if error:
                next_try = time.time() + RETRY[min(failures, len(RETRY) - 1)]
                failures += 1
                log(f"failed ({failures}) {ids}: {error}")
                # An archived thread does not answer, so say so at once, whatever failed before.
                if "archived" in error and not state["send"]["archived"]:
                    state["send"] = {"at": 0.0, "archived": True}
            else:
                seen |= {i["id"] for i in new}
                again -= seen
                save_seen(seen)
                failures, next_try = 0, 0.0
                # A task that was just asked about again needs no reminder right away.
                soon = time.time() + REMIND_AFTER
                state["tasks"] = {i: max(t, soon) if i in ids.split() else t for i, t in state["tasks"].items()}
                state["send"] = {"at": 0.0, "archived": False}
                save_state(state)
                log(f"sent {ids}")
        told = state["send"]
        if failures and (failures >= ALERT_AFTER or told["archived"] or told["at"]) and time.time() - told["at"] >= REPEAT:
            told["at"] = time.time()
            save_state(state)
            alert(core.T["a_archived"] if told["archived"] else core.T["a_failed"], core.T["a_new"])
        time.sleep(POLL)


if __name__ == "__main__":
    main()
