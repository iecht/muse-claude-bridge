"""End-to-end test against a throwaway state folder, board and key."""
import asyncio, hashlib, json, os, subprocess, sys, tempfile, time
from pathlib import Path

tmp = Path(tempfile.mkdtemp())
os.environ["MUSE_BRIDGE_HOME"] = str(tmp / "state")
fake = tmp / "claude"
fake.write_text('#!/bin/sh\necho "$@" >> "$(dirname "$0")/args"\ncat > /dev/null\necho "report password=hunter2 ok"\n')
fake.chmod(0o755)
os.environ["MUSE_BRIDGE_CLAUDE"] = str(fake)
agently = tmp / "agently"
agently.write_text('#!/bin/sh\nd=$(dirname "$0")\n[ -e "$d/mail-down" ] && { echo offline >&2; exit 1; }\nprintf "%s\\n" "$@" >> "$d/mails"\n')
agently.chmod(0o755)
os.environ["MUSE_BRIDGE_AGENTLY"] = str(agently)
# python test_bridge.py zh: the same with Chinese texts and a named user
language = {"language": "zh", "user_name": "Sam"} if "zh" in sys.argv[1:] else {}
PORT = 8799
board, repo = tmp / "bridge.md", tmp / "repo"
(tmp / "state").mkdir()
(tmp / "state/config.json").write_text(json.dumps({"port": PORT, "projects": {"demo": str(repo)}, "board": str(board), **language}))
import core, mailer, runner, httpx2 as httpx  # noqa: E402

assert (core.NEEDED == "需要 Sam 做什么") == bool(language)
board.write_text(f"# t\n\n{core.MUSE}\n\nold entry\n\n{core.CLAUDE}\n\nclaude entry\n", encoding="utf-8")
subprocess.run(["git", "init", "-q", str(repo)], check=True)
(repo / "a.txt").write_text("x")
KEY = core.new_key()
core.save_config({**core.config(), "browser": True})
URL = f"http://127.0.0.1:{PORT}/mcp"
HDR = {"Accept": "application/json, text/event-stream"}


async def rpc(c, method, params, **headers):
    return await c.post(URL, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                        headers={**HDR, "Authorization": f"Bearer {KEY}", **headers})


async def call(c, name, /, **args):
    r = (await rpc(c, "tools/call", {"name": name, "arguments": args})).json()["result"]
    return r.get("isError", False), json.dumps(r, ensure_ascii=False), r.get("structuredContent")


async def run():
    async with httpx.AsyncClient() as c:
        init = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}
        assert (await rpc(c, "initialize", init, Authorization="")).status_code == 401
        assert (await rpc(c, "initialize", init, Authorization="Bearer wrong")).status_code == 401
        assert (await c.get(f"http://127.0.0.1:{PORT}/")).status_code == 401
        assert (await rpc(c, "initialize", init, Authorization="", **{"X-API-Key": KEY})).status_code == 200
        assert (await rpc(c, "initialize", init, Host="evil.example")).status_code in (403, 421)
        assert (await rpc(c, "initialize", init)).status_code == 200
        tools = {t["name"] for t in (await rpc(c, "tools/list", {})).json()["result"]["tools"]}
        assert tools == {"dispatch_task", "task_status", "inbox_list", "inbox_read", "inbox_ack", "git_status", "leave_message", "put_file", "browser"}, tools
        for bad in ({"action": "evaluate", "text": "1"}, {"action": "goto", "url": "https://example.com", "script": "x"}):
            assert (await call(c, "browser", space="t", steps=[bad]))[0]
        assert (await call(c, "browser", space="t", steps=[{"action": "click"}]))[0]

        good = dict(title="T", instructions="do it", done_when="ok")
        err, text, _ = await call(c, "dispatch_task", project="../etc", **good)
        assert err and "unknown project" in text
        assert not (await call(c, "dispatch_task", project="demo", **good))[0]
        assert [t["status"] for t in core.items("tasks")] == ["pending_approval"]

        assert (await call(c, "dispatch_task", **good))[0]  # no project named and no default set
        core.save_config({**core.config(), "default_project": "demo"})
        assert not (await call(c, "dispatch_task", **good))[0]
        assert [t["project"] for t in core.items("tasks")] == ["demo", "demo"]
        core._path("tasks", core.items("tasks")[-1]["id"]).unlink()

        # read_only still waits while the switch is off
        assert "pending_approval" in (await call(c, "dispatch_task", project="demo", read_only=True, **good))[1]
        assert not (tmp / "args").exists()
        core.save_config({**core.config(), "auto_read_only": True})
        assert "pending_approval" in (await call(c, "dispatch_task", project="demo", **good))[1]
        for n in range(core.AUTO_PER_HOUR):
            assert '\\"queued\\"' in (await call(c, "dispatch_task", project="demo", read_only=True, **good))[1], n
        assert "pending_approval" in (await call(c, "dispatch_task", project="demo", read_only=True, **good))[1]
        for _ in range(200):
            if sum(t["status"] == "done" for t in core.items("tasks")) == core.AUTO_PER_HOUR: break
            await asyncio.sleep(0.1)
        states = [t["status"] for t in core.items("tasks")]
        assert states.count("done") == core.AUTO_PER_HOUR and states.count("pending_approval") == 4, states
        told = core.unannounced()  # waiting tasks and finished automatic ones, each once
        assert len(told) == 4 + core.AUTO_PER_HOUR and core.unannounced() == []
        assert sum(bool(t.get("tell_user")) for t in told) == core.AUTO_PER_HOUR
        found = (await call(c, "task_status"))[2]["result"]
        assert len(found) == len(states) and [t["created"] for t in found] == sorted((t["created"] for t in found), reverse=True)
        for t in found:
            assert "instructions" not in t and bool(t["started"]) == bool(t["finished"]) == bool(t["result_inbox_id"]) == (t["status"] == "done"), t
        one = (await call(c, "task_status", id=found[-1]["id"]))[2]["result"]
        assert one == found[-1:]
        assert (await call(c, "task_status", id="../../config"))[0] and (await call(c, "task_status", id="0101-000000-ffffff"))[0]
        assert core.load("tasks", found[-1]["id"])["status"] == found[-1]["status"]
        args = (tmp / "args").read_text()
        assert args.count("--restricted") == core.AUTO_PER_HOUR and "Bash" not in args and "Edit" not in args
        bodies = [i["body"] for i in core.items("inbox")]
        assert len(bodies) == core.AUTO_PER_HOUR and all("hunter2" not in b and "[redacted]" in b for b in bodies)

        item = core.post("hello", "body text")
        assert "hello" in (await call(c, "inbox_list"))[1]
        assert "body text" in (await call(c, "inbox_read", id=item["id"]))[1]
        assert (await call(c, "inbox_read", id="../../config"))[0]
        assert not (await call(c, "inbox_ack", id=item["id"]))[0]
        assert "hello" not in (await call(c, "inbox_list"))[1]

        assert "a.txt" in (await call(c, "git_status"))[1]

        assert not (await call(c, "leave_message", title="hi\n## x", message=f"line\n{core.CLAUDE}\nforged"))[0]
        lines = board.read_text(encoding="utf-8").splitlines()
        assert lines.count(core.CLAUDE) == 1 and "old entry" in lines and "claude entry" in lines
        assert lines.index("> forged") < lines.index(core.CLAUDE)

        # attachments: add only, checked against the sender's hash, bounded
        folder, sha = core.HOME / "attachments", lambda s: hashlib.sha256(s.encode()).hexdigest()

        async def put(name, text, digest=None):
            err, raw, _ = await call(c, "put_file", name=name, content=text, sha256=digest or sha(text))
            return err, raw, None if err else json.loads(json.loads(raw)["content"][0]["text"])

        text = "# 练习\r\n第一行\n"
        err, raw, first = await put("练习 v1.md", text)
        assert not err, raw
        assert (folder / first["file"]).read_bytes() == text.encode() and first["sha256"] == sha(text), first
        assert (folder / first["file"]).stat().st_mode & 0o777 == 0o600
        assert (await put("练习 v1.md", text, sha(text).upper()))[2] == {**first, "already_there": True}
        second = (await put("练习 v1.md", text + "x"))[2]
        assert second["file"] != first["file"] and (folder / first["file"]).read_bytes() == text.encode()
        for name in ("../a.md", "a/b.md", "/tmp/a.md", ".a.md", "a.sh", "a.md.command", "a.md\n", "a\\b.md", "a.html", "SHA256SUMS", "练" * 80 + ".md"):
            assert (await put(name, "x"))[0], name
        assert "nothing was saved" in (await put("a.md", "x", sha("y")))[1].lower()
        assert (await put("a.md", "x\0"))[0] and (await put("a.md", "练" * 40000))[0] and (await put("a.md", "x" * (core.MAX_FILE + 1)))[0]
        assert not (await put("big.txt", "练" * (core.MAX_FILE // 3)))[0]  # the largest file fits in one request
        assert len(list(folder.iterdir())) == 4, list(folder.iterdir())  # three files and the list
        assert subprocess.run(["shasum", "-a", "256", "-c", "SHA256SUMS"], cwd=folder, capture_output=True).returncode == 0
        for n in range(core.MAX_FILES - 3): (folder / f"0101-000000-{n:06x}_f.txt").write_text("x")
        assert "full" in (await put("a.md", "x"))[1]
        for n in range(core.MAX_FILES - 3): (folder / f"0101-000000-{n:06x}_f.txt").unlink()
        with open(folder / "0101-000000-ffffff_f.txt", "wb") as f: f.truncate(core.MAX_FILES_TOTAL)
        assert "full" in (await put("a.md", "x"))[1]
    log = (core.HOME / "logs/audit.log").read_text()
    assert KEY not in log and "rejected request" in log and "accepted from=" in log


cut = {**core.add_task("demo", "cut", "x", "y"), "status": "running", "auto": True, "created": "2020-01-01T00:00:00+09:00"}
core.save("tasks", cut); runner.recover()
again = core.load("tasks", cut["id"])  # a read-only task that was cut off runs once more, and fails the second time
assert again["status"] == "queued" and again["interrupted"] == 1 and "started" not in again and not core.items("inbox")
core.claim_task(cut["id"], "running", only="queued"); runner.recover()
assert core.load("tasks", cut["id"])["status"] == "failed"
# a finished automatic task wakes the listener, which can read the whole report; one from before this feature does not
ctl = [sys.executable, str(Path(__file__).with_name("bridgectl.py"))]
core.save("tasks", {**cut, "id": "0101-000000-bbbbbb", "status": "done"})
r = subprocess.run([*ctl, "watch", "--hook"], capture_output=True, text=True, timeout=30)
assert r.returncode == 2 and r.stderr.strip() == f"Muse read-only task finished: {cut['id']} in demo", r
r = subprocess.run([*ctl, "watch", "--hook", "--pending"], capture_output=True, text=True, timeout=30)
assert r.returncode == 2 and r.stderr.count(cut["id"]) == 1, r  # still unread, so a restart reports it again
assert "Interrupted by a restart" in subprocess.run([*ctl, "result", cut["id"]], capture_output=True, text=True).stdout
assert "tell_user" not in core.load("tasks", cut["id"])  # read once, no more reminders
(core.HOME / "announced.json").unlink()
core._path("tasks", "0101-000000-bbbbbb").unlink()
core._path("tasks", cut["id"]).unlink()
for i in core.items("inbox"): core._path("inbox", i["id"]).unlink()

CUT = core.T["cut_notice"].split("{")[0]
# reports: fixed sections, nothing lost, and a cut that says so
auto, by_hand = {"id": "0101-000000-cccccc", "title": "R", "auto": True}, {"id": "0101-000000-dddddd", "title": "R"}
whole = "\n".join(f"## {s}\n{s}-text" for s in core.SECTIONS)
assert core.format_report(by_hand, "done", whole)[0] == whole.replace("-text\n", "-text\n\n")
assert core.format_report(by_hand, "done", "just text\n## Other\nmore")[0].startswith(f"## {core.SUMMARY}\njust text\n## Other\nmore\n\n## {core.CHANGED}\n{core.UNSTATED}")
assert f"## {core.CHANGED}\n" + core.T["read_only"] in core.format_report(auto, "done", "x")[0]
assert f"## {core.CHANGED}\n" + core.T["not_run"] in core.format_report(by_hand, "rejected", "x")[0]
repeated = core.sections(f"## {core.SUMMARY}\na\n## {core.VERIFIED}\nb\n## {core.SUMMARY}\nc")
assert repeated[core.SUMMARY] == "a" and repeated[core.VERIFIED] == f"b\n## {core.SUMMARY}\nc"
for size, cut in ((core.MAX_REPORT - 200, False), (core.MAX_REPORT * 3, True)):
    text = whole.replace(core.CHANGED + "-text", "x" * size)
    body, was_cut = core.format_report(by_hand, "done", text)
    assert was_cut == cut == (CUT in body) and len(body) <= core.MAX_REPORT and core.NEEDED + "-text" in body, (size, len(body))
all_long, _ = core.format_report(by_hand, "done", "\n".join(f"## {s}\n" + "y" * 30000 for s in core.SECTIONS))
assert len(all_long) <= core.MAX_REPORT and all(f"## {s}\ny" in all_long for s in core.SECTIONS)
core.save("tasks", {**by_hand, "created": "2020-01-01T00:00:00+09:00", "status": "running", "project": "demo", "instructions": "x", "done_when": "y"})
runner.finish(core.load("tasks", by_hand["id"]), "done", whole + "z" * 30000)
assert CUT in core.items("inbox")[0]["body"]
r = subprocess.run([*ctl, "result", by_hand["id"]], capture_output=True, text=True, check=True)
assert "z" * 30000 in r.stdout and CUT not in r.stdout  # the whole report stays on the Mac
assert (core.HOME / "reports" / f"{by_hand['id']}.md").stat().st_mode & 0o77 == 0
core._path("tasks", by_hand["id"]).unlink()
for i in core.items("inbox"): core._path("inbox", i["id"]).unlink()

# a rejection reaches Muse, with the user's reason when there is one
for extra, want in (([], False), (["--reason", "too\nbroad token=abc123"], True)):
    rid = core.add_task("demo", "no", "x", "y")["id"]
    subprocess.run([*ctl, "reject", rid, *extra], check=True, capture_output=True)
    said = next(i["body"] for i in core.items("inbox") if i["task_id"] == rid)
    assert core.load("tasks", rid)["status"] == "rejected" and "The user rejected this task." in said and "abc123" not in said
    assert (core.T["reason"].format(reason="too broad") in said) == want and core.T["not_run"] in said
    core._path("tasks", rid).unlink()
for i in core.items("inbox"): core._path("inbox", i["id"]).unlink()

# the listening session: the hook wakes it, then claim and finish report to Muse
ctl = [sys.executable, str(Path(__file__).with_name("bridgectl.py"))]
tid = core.add_task("demo", "hooked", "x", "y")["id"]
core.save_config({**core.config(), "notify_session": "cse_0123456789abc"})
assert subprocess.run([*ctl, "watch", "--hook"], capture_output=True, timeout=30).returncode == 0  # a project thread does this job
assert not (core.HOME / "announced.json").exists()
core.save_config({**core.config(), "notify_session": ""})
r = subprocess.run([*ctl, "watch", "--hook"], capture_output=True, text=True, timeout=30)
assert r.returncode == 2 and tid in r.stderr, r
r = subprocess.run([*ctl, "watch", "--hook", "--pending"], capture_output=True, text=True, timeout=30)
assert r.returncode == 2 and r.stderr.count(tid) == 1, r  # reported again after a restart
(tmp / "report").write_text("ok token=abc123")
assert subprocess.run([*ctl, "finish", tid, "done", str(tmp / "report")], capture_output=True).returncode != 0
subprocess.run([*ctl, "claim", tid], check=True, capture_output=True)
r = subprocess.run([*ctl, "finish", tid, "done", str(tmp / "report")], capture_output=True, text=True)
assert r.returncode and core.VERIFIED in r.stderr and core.load("tasks", tid)["status"] == "running" and not core.items("inbox"), r
(tmp / "report").write_text(whole.replace(core.SUMMARY + "-text", "ok token=abc123"))
subprocess.run([*ctl, "finish", tid, "done", str(tmp / "report")], check=True)
assert core.load("tasks", tid)["started"] and core.load("tasks", tid)["finished"]
assert core.load("tasks", tid)["status"] == "done" and "abc123" not in core.items("inbox")[0]["body"]
core._path("tasks", tid).unlink()
(core.HOME / "announced.json").unlink()
for i in core.items("inbox"): core._path("inbox", i["id"]).unlink()

# a listener that restarts after a crash waits for the old copy to let go of the lock
core.leave("lock", "x")
held = subprocess.Popen([sys.executable, "-c", "import fcntl,sys,time; f=open(sys.argv[1],'w'); fcntl.flock(f,fcntl.LOCK_EX); print(1,flush=True); time.sleep(3)",
                         str(core.HOME / "listener.lock")], stdout=subprocess.PIPE)
held.stdout.readline()
r = subprocess.run([*ctl, "watch", "--hook"], capture_output=True, text=True, timeout=30)
assert r.returncode == 2 and "left a message" in r.stderr, r
held.wait()
core._path("messages", core.items("messages")[-1]["id"]).unlink()

# an approved task that was cut off waits for approval again and is announced again; it never restarts by itself
ago = lambda s: (core.now() - core.timedelta(seconds=s)).isoformat(timespec="seconds")
real_boot, core.boot_time = core.boot_time, lambda: 0.0
def begun(seconds, **extra):
    return core.claim_task(tid, "running", **extra) and core.save("tasks", {**core.load("tasks", tid), "started": ago(seconds)})
tid = core.add_task("demo", "half", "x", "y")["id"]
assert [t["id"] for t in core.unannounced()] == [tid]
begun(100)
assert core.check_running() == [] and core.unannounced() == [] and core.load("tasks", tid)["status"] == "running"
core.boot_time = lambda: core.now().timestamp() - 50  # the Mac restarted after the task began
assert core.check_running() == [tid] and core.check_running() == []
half = core.load("tasks", tid)
assert half["status"] == "pending_approval" and half["interrupted"] == 1 and "started" not in half
assert [t["id"] for t in core.unannounced()] == [tid] and core.progress(half, [])["interrupted"] == 1

# --- why a task waits: a question the user has not answered holds back everything behind it ---
import io, types, bridgectl  # noqa: E402
hook = lambda state, text="": (setattr(sys, "stdin", io.StringIO(json.dumps({"tool_input": {"questions": [{"question": text}]}}))),  # noqa: E731
                               bridgectl.question(types.SimpleNamespace(state=state)))
why = lambda t: core.queue_state(core.load("tasks", t["id"]), core.items("tasks")).get("waiting")  # noqa: E731
core.save_config({**core.config(), "notify_session": ""})
one, two = (core.add_task("demo", n, "do", "done") for n in ("one", "two"))
assert why(one) is None                                    # no duty thread, nothing to say
core.save_config({**core.config(), "notify_session": "cse_0123456789abc"})
assert (why(one), why(two)) == ("not_asked_yet",) * 2
hook("open", f"Approve {one['id']}?")
assert (why(one), why(two)) == ("asked", "behind_open_question") and core.open_question()
hook("closed")
assert (why(one), why(two)) == ("asked", "not_asked_yet") and core.open_question() is None
hook("open", f"Approve {two['id']}?")
os.utime(core.HOME / "thread-server.started", (time.time() + 5,) * 2) if (core.HOME / "thread-server.started").exists() else None
sys.stdin = io.StringIO("not json")
bridgectl.question(types.SimpleNamespace(state="open"))   # a broken hook input does no harm
talk = core.HOME / "talk.jsonl"
talk.write_text('{"type":"user"}\n')
for on in (False, True):                                 # the mark that keeps the session out of the app's sidebar
    core.save_config({**core.config(), "hide_duty_session": on})
    sys.stdin = io.StringIO(json.dumps({"transcript_path": str(talk)}))
    bridgectl.question(types.SimpleNamespace(state="closed"))
    assert (core.HOME / "talk" / "archived.json").exists() == on
assert json.loads((core.HOME / "talk" / "archived.json").read_text())["archived"] is True
old = '{"type":"user","text":"\\"requestId\\":"}\n{"type":"assistant","requestId":"req_011CiUDkBD96MiKqx9Exqm1V","n":1}\n{"cut'
talk.write_text(old)
assert bridgectl.as_background(talk) and bridgectl.as_background(talk)  # in place, once, and nothing else changes
new = talk.read_text()
assert len(new) == len(old) and new.count("sdk-cli") == 1 and new.split("\n")[::2] == old.split("\n")[::2]
assert json.loads(new.split("\n")[1]) == {"type": "assistant", "entrypoint": "sdk-cli", "n": 1}
core.claim_task(one["id"], "running")
assert why(one) is None
for t in (one, two):
    core._path("tasks", t["id"]).unlink()
core.save_config({**core.config(), "notify_session": "", "hide_duty_session": False})

core.boot_time = lambda: 0.0
gone = subprocess.Popen(["true"]); gone.wait()
begun(5, pid=os.getpid())
assert core.check_running() == []                       # its program is still there
core.save("tasks", {**core.load("tasks", tid), "pid": gone.pid})
assert core.check_running() == [tid] and "pid" not in core.load("tasks", tid) and core.unannounced()
begun(core.OVERDUE + 60)                                # maybe still going on: ask, do not touch it
assert core.check_running() == [] and core.load("tasks", tid)["status"] == "running"
r = subprocess.run([*ctl, "watch", "--hook"], capture_output=True, text=True, timeout=30)
assert r.returncode == 2 and "maybe interrupted: " + tid in r.stderr, r
assert core.check_running() == [] and core.unannounced() == []  # once
r = subprocess.run([*ctl, "reopen", tid], capture_output=True, text=True, check=True)
assert "Interrupted 3 time(s)" in r.stdout and core.load("tasks", tid)["status"] == "pending_approval"
assert subprocess.run([*ctl, "reopen", tid], capture_output=True).returncode != 0
assert "overdue" not in core.load("tasks", tid)
begun(100)
mark = core.HOME / "thread-server.started"; mark.touch()  # the duty thread's server restarted
assert core.check_running() == [tid]
mark.unlink()
assert core.items("inbox") == []                        # Muse gets no report for a task that is not over
core.boot_time = real_boot
core._path("tasks", tid).unlink(); (core.HOME / "announced.json").unlink()

# a message from Muse wakes the hook once and can be read back
core.leave("hello", "posted")
mid = core.items("messages")[-1]["id"]
r = subprocess.run([*ctl, "watch", "--hook"], capture_output=True, text=True, timeout=30)
assert r.returncode == 2 and f"Muse left a message: {mid}" in r.stderr, r
assert "posted" in subprocess.run([*ctl, "messages", mid], capture_output=True, text=True).stdout
assert not core.unannounced()

# email notices: off without an address, a bare signal, retried, capped, skipped once read
import logging  # noqa: E402
quiet = logging.getLogger("test"); quiet.addHandler(logging.NullHandler()); quiet.propagate = False
task = {"id": "0101-000000-aaaaaa", "title": "Mail\nme"}
runner.finish({**task, "status": "running"}, "done", "PRIVATE REPORT")
assert "mail" not in core.items("inbox")[0] and not mailer.step(quiet)
core.save_config({**core.config(), "notify_email": "muse@example.com"})
(tmp / "mail-down").touch()
core.report(task, "done", "PRIVATE REPORT")
mailed = lambda: next(i for i in core.items("inbox") if "mail" in i)
state = lambda: mailed()["mail"]
assert mailer.step(quiet) and state()["status"] == "pending" and state()["tries"] == 1
assert not mailer.step(quiet)  # waits before the retry
(tmp / "mail-down").unlink()
mailer.update(mailed()["id"], at="2020-01-01T00:00:00+09:00")
assert mailer.step(quiet) and state()["status"] == "sent" and not mailer.step(quiet)
sent = (tmp / "mails").read_text()
assert "[MUSE-BRIDGE] " + core.T["outcomes"]["done"][0] + core.T["mail_colon"] + "Mail me 0101-000000-aaaaaa" in sent and core.T["mail_title"].format(v="Mail me") in sent and core.T["mail_outcome"].format(v=core.T["outcomes"]["done"][1]) in sent and "muse@example.com" in sent and mailed()["id"] in sent
assert "PRIVATE REPORT" not in sent and sent.count("+send") == 1
r = subprocess.run([*[sys.executable, str(Path(__file__).with_name("bridgectl.py"))], "send", "Hello Muse", "SECRET BODY"], check=True, capture_output=True, text=True)
assert mailer.step(quiet) and r.stdout.strip() in (tmp / "mails").read_text() and not any(w in (tmp / "mails").read_text() for w in ("SECRET BODY",)) and core.T["new_message"] + core.T["mail_colon"] + "Hello Muse" in (tmp / "mails").read_text()
core.ack(core.post("read already", "x", mail=True)["id"])
assert mailer.step(quiet) and [i["mail"]["status"] for i in core.items("inbox") if i["title"] == "read already"] == ["skipped"]
for n in range(mailer.PER_DAY): core.post(f"n{n}", "x", mail=True)
while mailer.step(quiet): pass
assert (tmp / "mails").read_text().count("+send") == mailer.PER_DAY
assert sum(i.get("mail", {}).get("status") == "pending" for i in core.items("inbox")) == 2  # two went out before the loop
core.save_config({**core.config(), "notify_email": ""})
core._path("tasks", task["id"]).unlink()
for i in core.items("inbox"): core._path("inbox", i["id"]).unlink()

p = subprocess.Popen([sys.executable, str(Path(__file__).with_name("server.py"))])
try:
    for _ in range(50):
        try:
            httpx.get(URL); break
        except httpx.TransportError:
            time.sleep(0.2)
    asyncio.run(run())
    print("ALL PASSED")
finally:
    p.terminate(); p.wait()
