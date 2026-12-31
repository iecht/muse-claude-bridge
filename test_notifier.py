"""Test the notifier against a throwaway state folder and a fake claude."""
import os, sys, tempfile, types
from pathlib import Path

tmp = Path(tempfile.mkdtemp())
os.environ["MUSE_BRIDGE_HOME"] = str(tmp / "state")
if "zh" in sys.argv[1:]:  # the same with Chinese texts
    (tmp / "state").mkdir()
    (tmp / "state/config.json").write_text('{"language": "zh"}')
import core, notifier  # noqa: E402

AGAIN, LATER = core.T["n_again"].split("{")[0], core.T["n_later"].split("{")[0]
fake = tmp / "claude"
fake.write_text('#!/bin/sh\nd=$(dirname "$0")\necho "$@" > "$d/args"\ncat > "$d/text"\n'
                '[ -e "$d/down" ] && { echo \'{"ok":false,"error":"offline"}\'; exit 1; }\necho \'{"ok":true}\'\n')
fake.chmod(0o755)
notifier.CLAUDE = fake
board = tmp / "bridge.md"  # without this, core.leave would write to the real board
board.write_text(f"{core.MUSE}\n\n{core.CLAUDE}\n", encoding="utf-8")
core.save_config({**core.config(), "projects": {"demo": str(tmp)}, "default_project": "demo", "board": str(board)})
core.save("messages", {"id": "old-message", "created": "1", "title": "t", "body": "b"})
seen = notifier.load_seen()
assert notifier.fresh(seen) == []
core.leave("SECRET NOTE", "b")
auto = core.add_task("demo", "SECRET CHECK", "look", "done")
core.save("tasks", {**auto, "status": "done", "tell_user": True})
task = core.add_task("demo", "SECRET TITLE", "do x", "done")
new = notifier.fresh(seen)
text = notifier.compose(new)
assert len(new) == 3 and all(i["id"] in text for i in new)
assert "SECRET" not in text and "do x" not in text
assert [w in text for w in (core.T[k].split("{")[0] for k in ("n_message", "n_finished", "n_waiting"))] == [True] * 3
assert "not set" in notifier.send(text)
core.save_config({**core.config(), "notify_session": "cse_0123456789abc"})
assert notifier.send(text) == ""
assert "--cloud cse_0123456789abc" in (tmp / "args").read_text() and (tmp / "text").read_text() == text
(tmp / "down").touch()
assert notifier.send(text) == "offline"
assert core.load("tasks", task["id"])["status"] == "pending_approval"  # never claimed
assert not (core.HOME / "announced.json").exists()                     # the listening session still hears it

# A restart of the thread server counts once it has stayed up for a while.
mark = core.HOME / "thread-server.started"
assert notifier.restarted(7.0) == 7.0  # no thread server yet
mark.touch()
assert notifier.restarted(7.0) == 7.0
os.utime(mark, (1000, 1000))
assert notifier.restarted(7.0) == 1000

# --- the whole loop, with a fake clock; nothing is sent and nothing pops up ---
real_time, START = notifier.time, 1_800_000_000.0
OLD, NEW = "session_OLDOLDOLDOLD", "session_NEWNEWNEWNEW"
clock, sends, alerts = [START], [], []
real_stable, STATE = notifier.server_stable, notifier.state_path()


class Stop(Exception):
    pass


def run(until, sender=lambda session: "", events=(), stable=lambda: True, reset=True):
    """Run the loop to `until` seconds after START. Return the times of the sends and of the Mac notifications."""
    if reset:
        clock[0] = START
        for d in ("tasks", "messages"):
            for f in (core.HOME / d).glob("*.json"):
                f.unlink()
        core.save_config({**core.config(), "notify_session": OLD})
        notifier.save_seen(set())
        STATE.unlink(missing_ok=True)
        os.utime(mark, (1000, 1000))
    sends.clear(), alerts.clear()
    todo = sorted(events, key=lambda e: e[0])

    def sleep(seconds):
        clock[0] += seconds
        while todo and todo[0][0] <= clock[0] - START:
            todo.pop(0)[1]()
        if clock[0] - START > until:
            raise Stop

    def send(text):
        error = sender(core.config()["notify_session"])
        sends.append((int(clock[0] - START), error, text))
        return error

    notifier.time = types.SimpleNamespace(time=lambda: clock[0], sleep=sleep)
    notifier.send, notifier.server_stable, notifier.log = send, stable, lambda text: None
    notifier.alert = lambda text, title="": alerts.append((int(clock[0] - START), text))
    if reset:
        run.task = core.add_task("demo", "SECRET TITLE", "do x", "done")["id"]
    try:
        notifier.main()
    except Stop:
        pass
    return [t for t, _, _ in sends], [t for t, _ in alerts]


def close(status):
    return lambda: core.claim_task(run.task, status)


def near(got, want, slack=65):
    assert len(got) == len(want) and all(0 <= g - w <= slack for g, w in zip(got, want)), (got, want)


# 1 and 2. A task nobody handles ("later" looks the same): after ten minutes, then hourly, until it is decided.
s, a = run(4 * 3600)
assert a == []  # reminders go to the thread only, not to the Mac
near(s, [0, 600, 4200, 7800, 11400])
assert AGAIN not in sends[0][2] and AGAIN in sends[1][2] and LATER in sends[1][2]
assert all("SECRET" not in t for _, _, t in sends) and core.load("tasks", run.task)["status"] == "pending_approval"
assert core.items("inbox") == []  # nothing goes to Muse
for status in ("running", "rejected"):
    s, a = run(4 * 3600, events=[(5000, close(status))])
    assert a == []
    near(s, [0, 600, 4200])
assert run(3600, events=[(300, close("running"))]) == ([0], [])  # decided in time: no reminder

# A task that was cut off is asked about again, and one that has run very long is reported hourly until it is settled.
def cut_off():
    with core.locked():
        core.put_back(core.load("tasks", run.task))


def overdue():
    core.save("tasks", {**core.load("tasks", run.task), "overdue": True})


s, _ = run(2000, events=[(100, close("running")), (700, cut_off)])
near(s, [0, 1300])
assert core.T["n_interrupted"].split("{")[0] in sends[1][2]
s, _ = run(9000, events=[(100, close("running")), (700, overdue), (6000, lambda: core.end_task(core.load("tasks", run.task), "done"))])
near(s, [0, 1300, 4900])
assert core.T["n_overdue"].split("{")[0] in sends[1][2] and all("SECRET" not in t for _, _, t in sends)

# An open question holds the thread: the coordinating session hears once what waits behind it, reminders do not pile up,
# and after the answer the thread gets some time to read what queued up.
sent_to = []
question = lambda t, asked=(): lambda: core.write_private(  # noqa: E731
    core.HOME / "question.json", core.json.dumps({"open": t and START + t, "asked": {i: START + 1 for i in asked}}))
real_tell = notifier.tell_blocked


def later():
    run.second = core.add_task("demo", "SECRET SECOND", "do y", "done")["id"]


def tell(state, since):
    keep, notifier.send = notifier.send, lambda text, to="": sent_to.append((int(clock[0] - START), to, text)) or ""
    real_tell(state, since)
    notifier.send = keep


notifier.tell_blocked = tell
s, a = run(5 * 3600, events=[(50, lambda: question(50, [run.task])()), (1000, later), (4 * 3600, question(None))])
assert a == [] and [to for _, to, _ in sent_to] == ["notify_coordinator"] * 2, sent_to
near([t for t, _, _ in sent_to], [1000, 1000 + 3 * 3600])
assert run.second in sent_to[0][2] and run.task not in sent_to[0][2] and "SECRET" not in sent_to[0][2]
near(s, [0, 1000, 4 * 3600 + 600])  # the first task, the second one, then one reminder for both
sent_to.clear()
run(3600, events=[(50, lambda: question(50, [run.task])())])
assert sent_to == []                # nothing waits behind it
question(None)()
notifier.tell_blocked = real_tell

# Restarts keep the plan: no burst of reminders, and the next reminder comes when it was due.
run(700)
for stop in range(1000, 4000, 300):
    assert run(stop, reset=False) == ([], []), stop
near(run(4300, reset=False)[0], [4200])
STATE.write_text("broken")  # a lost plan starts over instead of reminding at once
now = clock[0] - START
near(run(now + 700, reset=False)[0], [now + 600])
clock[0] += 5 * 86400       # five days off: one reminder, not one per missed hour
assert len(run(clock[0] - START + 60, reset=False)[0]) == 1

# A restart of the thread server just before a reminder asks once, not twice.
s, a = run(1000, events=[(450, lambda: os.utime(mark, (clock[0], clock[0])))])
near(s, [0, 540])
assert a == []

# 3. The thread server cannot start: one notification after five minutes, then hourly; it stops after recovery.
quiet = [(100, close("running"))]
down = lambda: not 1000 <= clock[0] - START < 9000  # noqa: E731
near(run(4 * 3600, events=quiet, stable=down)[1], [1240, 4840, 8440], 65)
assert run(3600, events=quiet, stable=lambda: not 1000 <= clock[0] - START < 1200) == ([0], [])  # a normal restart
assert run(3600, events=quiet, stable=lambda: None) == ([0], [])                              # stopped on purpose
run(2000, events=quiet, stable=lambda: False)
assert run(3000, stable=lambda: False, reset=False) == ([], [])  # a restart of the notifier does not repeat it


def set_session(value):
    return lambda: core.save_config({**core.config(), "notify_session": value})


failed = lambda: [t for t, text in alerts if text in (core.T["a_failed"], core.T["a_archived"])]  # noqa: E731
archived = lambda session: "" if session == NEW else "cloud session x is archived"  # noqa: E731

# 4. A new thread gets the backlog at once, although the next attempt was half an hour away.
s, _ = run(2000, archived, [(800, set_session(NEW))])
near(s, [0, 30, 150, 750, 800], 10)
assert sends[-1][1] == "" and failed() == [0]
run(900, archived, [(800, set_session("session_ALSOARCHIVED"))])
near(failed(), [0, 800], 10)

# 5. A lasting failure is repeated hourly; "archived" is told at once, also after another kind of failure.
run(3 * 3600 - 60, lambda session: "offline")
near(failed(), [150, 3750, 7350], 10)
run(3 * 3600 - 60, archived)
near(failed(), [0, 3600, 7200], 10)
run(3000, lambda session: "offline" if clock[0] - START < 100 else "is archived")
near(failed(), [150], 10)
run(5000, lambda session: "offline" if clock[0] - START < 1000 else "is archived")
near(failed(), [150, 2550], 10)
run(1000, archived)
run(2000, archived, reset=False)  # a restart during the failure stays quiet
assert failed() == []
run(3 * 3600, lambda session: "offline" if clock[0] - START < 1000 else "")
near(failed(), [150], 10)

# The real check of the thread server, with a fake launchctl.
notifier.time, real_run = real_time, notifier.subprocess.run
for out, code, age, want in (('"PID" = 1;', 0, 500, True), ('"PID" = 1;', 0, 5, False), ("", 0, 500, False), ("", 113, 5, None)):
    now = real_time.time() - age
    os.utime(mark, (now, now))
    notifier.subprocess.run = lambda *a, **k: types.SimpleNamespace(returncode=code, stdout=out)
    assert real_stable() is want, (out, code, age)
notifier.subprocess.run = real_run
print("ok")
