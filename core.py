"""Shared storage for the Muse <-> Claude Code bridge."""
import fcntl, hashlib, hmac, json, os, re, secrets, subprocess, tempfile, unicodedata
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

import texts

HOME = Path(os.environ.get("MUSE_BRIDGE_HOME", Path.home() / ".local/share/muse-bridge/state"))
JST = timezone(timedelta(hours=9))
ID_RE = re.compile(r"^[a-z0-9-]{6,40}$")
MAX_PENDING = 20
MAX_REPORT = 20000  # characters of one report that go to Muse
AUTO_PER_HOUR = 6
OVERDUE = 3 * 3600  # seconds an approved task may run before the session is asked whether it still does
FILE_NAME = re.compile(r"\w[\w .()-]*\.(md|csv|txt|json)")  # no path separators, no leading dot
MAX_FILE, MAX_FILES, MAX_FILES_TOTAL = 100 * 1024, 200, 20 * 1024 * 1024  # bytes, count, bytes
DEFAULTS = {
    "port": 8765,
    "public_hosts": [],       # tunnel hostnames, e.g. ["bridge.example.com"]
    "auto_read_only": False,  # run read-only tasks without approval
    "browser": False,         # let Muse operate the ego browser with fixed steps (see browser.py)
    "notify_email": "",       # where to send notices about new inbox messages; empty turns them off
    "projects": {},           # name -> absolute path; the only folders Muse can name
    "default_project": "",    # used when Muse names no project; empty: Muse has to name one
    "language": "en",         # of reports, notices and emails: "en" or "zh" (see texts.py)
    "user_name": "",          # what those texts call the user; empty: "the user"
    "notify_session": "",     # the project thread that notifier.py wakes (cse_...); empty: use the listening session
    "notify_coordinator": "", # the project's coordinating session (cse_...): told when that thread is stuck behind an open question
    "hide_duty_session": False, # keep that thread's session on the Mac out of the desktop app's sidebar
    "board": str(Path.home() / "Library/Application Support/MUSE/bridge.md"),
}


class BridgeError(ToolError):
    """An error that is safe to show to the remote caller."""


def now():
    return datetime.now(JST)


def ensure_dirs():
    for d in (HOME, HOME / "tasks", HOME / "inbox", HOME / "messages", HOME / "reports", HOME / "attachments", HOME / "logs"):
        d.mkdir(parents=True, exist_ok=True)
        d.chmod(0o700)


def write_private(path, text):
    """Replace a file atomically; the result is readable by the owner only."""
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


@contextmanager
def locked():
    ensure_dirs()
    with open(HOME / ".lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def config():
    p = HOME / "config.json"
    return {**DEFAULTS, **(json.loads(p.read_text()) if p.exists() else {})}


def save_config(cfg):
    ensure_dirs()
    write_private(HOME / "config.json", json.dumps(cfg, indent=2, ensure_ascii=False))


# --- key: only its SHA-256 is stored ---
def new_key():
    key = "mb_" + secrets.token_urlsafe(32)
    ensure_dirs()
    write_private(HOME / "key.sha256", hashlib.sha256(key.encode()).hexdigest())
    return key


def key_ok(candidate):
    p = HOME / "key.sha256"
    if not candidate or not p.exists():
        return False
    digest = hashlib.sha256(candidate.encode("utf-8", "replace")).hexdigest()
    return hmac.compare_digest(digest, p.read_text().strip())


# --- tasks and inbox: one JSON file per item ---
def _path(kind, item_id):
    if not ID_RE.match(item_id):
        raise BridgeError("invalid id")
    return HOME / kind / f"{item_id}.json"


def load(kind, item_id):
    p = _path(kind, item_id)
    if not p.exists():
        raise BridgeError("no such item")
    return json.loads(p.read_text())


def save(kind, item):
    write_private(_path(kind, item["id"]), json.dumps(item, indent=2, ensure_ascii=False))


def items(kind):
    ensure_dirs()
    out = [json.loads(p.read_text()) for p in (HOME / kind).glob("*.json")]
    return sorted(out, key=lambda i: i["created"])


def new_id():
    return now().strftime("%m%d-%H%M%S-") + secrets.token_hex(3)


def add_task(project, title, instructions, done_when, read_only=False):
    cfg = config()
    project = project or cfg["default_project"]
    if project not in cfg["projects"]:
        raise BridgeError("unknown project; call git_status for the allowed names")
    with locked():
        known = items("tasks")
        if sum(t["status"] in ("pending_approval", "queued") for t in known) >= MAX_PENDING:
            raise BridgeError("too many tasks are already waiting")
        hour_ago = (now() - timedelta(hours=1)).isoformat(timespec="seconds")
        recent = sum(bool(t.get("auto")) and t["created"] > hour_ago for t in known)
        auto = bool(read_only and cfg["auto_read_only"] and recent < AUTO_PER_HOUR)
        task = {"id": new_id(), "created": now().isoformat(timespec="seconds"),
                "status": "queued" if auto else "pending_approval",
                "auto": auto, "read_only": bool(read_only), "project": project, "title": title,
                "instructions": instructions, "done_when": done_when}
        save("tasks", task)
    return task


def claim_task(task_id, status, only="pending_approval", **extra):
    """Move a task out of its waiting state exactly once."""
    with locked():
        task = load("tasks", task_id)
        if task["status"] != only:
            raise BridgeError(f"task is already {task['status']}")
        task = {**task, "status": status, **extra}
        task["started" if status == "running" else "finished"] = now().isoformat(timespec="seconds")
        save("tasks", task)
    return task


def end_task(task, outcome, **extra):
    """Record how a running task ended."""
    with locked():
        save("tasks", {**task, "status": outcome, "finished": now().isoformat(timespec="seconds"), **extra})


# --- interrupted tasks ---
def boot_time():
    """When the Mac started, in seconds since 1970; 0 if unknown."""
    try:
        out = subprocess.run(["/usr/sbin/sysctl", "-n", "kern.boottime"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return 0.0
    m = re.search(r"sec = (\d+)", out)
    return float(m[1]) if m else 0.0


def session_start():
    """When the program that serves the thread which carries out approved tasks last started; 0 if there is none."""
    try:
        return (HOME / "thread-server.started").stat().st_mtime
    except FileNotFoundError:
        return 0.0


# --- the question that the duty thread has open ---
# AskUserQuestion holds the whole thread until the user answers; new notices only queue up behind it. The hooks in
# duty/settings.json record that here, so that notifier.py and Muse can tell "asked" from "still in the queue".
TASK_ID = re.compile(r"\b\d{4}-\d{6}-[0-9a-f]{6}\b")


def _question():
    try:
        q = json.loads((HOME / "question.json").read_text())
        return {"open": q["open"] and float(q["open"]), "asked": {i: float(t) for i, t in q["asked"].items()}}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"open": None, "asked": {}}


def question_opened(text):
    """The thread is about to ask the user. text: the question; the task ids in it count as put to the user."""
    with locked():
        t = now().timestamp()
        q = _question()
        pending = {i["id"] for i in items("tasks") if i["status"] == "pending_approval"}
        asked = {**q["asked"], **{i: t for i in TASK_ID.findall(text)}}
        write_private(HOME / "question.json", json.dumps({"open": t, "asked": {i: v for i, v in asked.items() if i in pending}}))


def question_closed():
    with locked():
        q = _question()
        if q["open"]:
            write_private(HOME / "question.json", json.dumps({**q, "open": None}))


def open_question():
    """Since when a question has been open, in seconds since 1970; None if there is none. A restart closes it."""
    since = _question()["open"]
    return since if since and since >= session_start() else None


def asked_at(task_id):
    """When the user was asked about a task; None if not yet, or if a restart took the question away unanswered."""
    t = _question()["asked"].get(task_id)
    return t if t and t >= session_start() else None


def queue_state(task, tasks):
    """Why a task still waits for approval, for Muse. Nothing about the other tasks or the question is given away."""
    if task["status"] != "pending_approval" or not config()["notify_session"]:
        return {}
    asked, since = asked_at(task["id"]), open_question()
    stamp = lambda t: datetime.fromtimestamp(t, JST).isoformat(timespec="seconds")
    ahead = sum(t["created"] < task["created"] and not t.get("auto") and t["status"] in ("pending_approval", "running") for t in tasks)
    if asked:
        return {"waiting": "asked", "waiting_since": stamp(asked), "tasks_ahead": ahead}
    if since:
        return {"waiting": "behind_open_question", "waiting_since": stamp(since), "tasks_ahead": ahead}
    return {"waiting": "not_asked_yet", "waiting_since": task["created"], "tasks_ahead": ahead}


def forget(task_id):
    """Let the listening session hear about a task once more. Call with the lock held."""
    q = _question()
    if q["asked"].pop(task_id, None):  # the earlier question no longer counts
        write_private(HOME / "question.json", json.dumps(q))
    path = HOME / "announced.json"
    if path.exists():
        write_private(path, json.dumps(sorted(set(json.loads(path.read_text())) - {task_id})))


def put_back(task):
    """Undo a claim after an interruption. Call with the lock held."""
    task = {k: v for k, v in task.items() if k not in ("started", "pid", "overdue")}
    task.update(status="queued" if task.get("auto") else "pending_approval", interrupted=task.get("interrupted", 0) + 1)
    save("tasks", task)
    forget(task["id"])
    return task


def reopen(task_id):
    """Put a running task that nobody works on any more back in line. An approved one needs the user's approval again."""
    with locked():
        task = load("tasks", task_id)
        if task["status"] != "running" or task.get("auto"):
            raise BridgeError("only an approved task that is marked as running can be reopened")
        return put_back(task)


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def check_running():
    """Look for approved tasks that were cut off. One is put back when the Mac or the thread server restarted or its program is gone;
    it may be half done, so it never starts again without a new approval. One that has only taken very long may still
    be going on: it is marked, so that the listening session is asked. Return the ids that were put back."""
    back, boot = [], boot_time()
    with locked():
        for task in items("tasks"):
            if task["status"] != "running" or task.get("auto") or not task.get("started"):
                continue
            start = datetime.fromisoformat(task["started"]).timestamp()
            if start < boot or start < session_start() or ("pid" in task and not alive(task["pid"])):
                back.append(put_back(task)["id"])
            elif "pid" not in task and not task.get("overdue") and now().timestamp() - start > OVERDUE:
                save("tasks", {**task, "overdue": True})
                forget(task["id"])
    return back


def needs_user(task):
    """A task that waits for approval, or one that may have been cut off."""
    return task["status"] == "pending_approval" or bool(task["status"] == "running" and task.get("overdue"))


def progress(task, inbox, tasks=()):
    """What Muse may see of a task it sent. Times are None when unknown (tasks from before they were recorded)."""
    found = [i["id"] for i in inbox if i.get("task_id") == task["id"]]
    return {**{k: task.get(k) for k in ("id", "title", "project", "read_only", "status", "created", "started", "finished")},
            "interrupted": task.get("interrupted", 0),
            "result_inbox_id": found[-1] if found else None, **queue_state(task, tasks)}


def post(title, body, task_id=None, mail=False):
    """Leave a message for Muse. With mail=True the server also emails a notice (see mailer.py)."""
    with locked():
        item = {"id": new_id(), "created": now().isoformat(timespec="seconds"),
                "title": title, "body": body, "task_id": task_id, "acked": False}
        if mail and config()["notify_email"]:
            item["mail"] = {"status": "pending", "tries": 0, "at": item["created"]}
        save("inbox", item)
    return item


# --- reports: always the same sections, in the same order ---
T = texts.load(config()["language"], config()["user_name"])
SECTIONS, UNSTATED = T["sections"], T["unstated"]
SUMMARY, CHANGED, VERIFIED, NOT_DONE, NEEDED = SECTIONS
HEADING = re.compile(r"^#{1,6}\s*(" + "|".join(map(re.escape, SECTIONS)) + r")\s*[:：]?\s*$")
REPORT_FORMAT = (f"Write the report under exactly these Markdown headings, in this order, and write {T['none']} where there is nothing to say:\n"
                 + "\n".join(f"## {s}" for s in SECTIONS)
                 + f"\nUnder {VERIFIED} list only what was actually checked and how; put anything skipped or unverified under {NOT_DONE}.")


def sections(text):
    """Split a report at the first use of each heading. Text before the first one belongs to the summary."""
    out, current = {s: [] for s in SECTIONS}, SECTIONS[0]
    left = set(SECTIONS)
    for line in text.splitlines():
        m = HEADING.match(line)
        if m and m[1] in left:
            current = m[1]
            left.remove(current)
        else:
            out[current].append(line)
    return {s: "\n".join(lines).strip() for s, lines in out.items()}


def shared_cap(lengths, budget):
    """The most characters each part may keep so that all fit; short parts leave their share to long ones."""
    for n, length in enumerate(sorted(lengths)):
        share = budget // (len(lengths) - n)
        if length > share:
            return share
        budget -= length
    return max(lengths)


def format_report(task, outcome, text):
    """Return the report with every section present, and whether it had to be cut to MAX_REPORT.
    Only the longest sections are cut, so what the user has to do is not lost at the end."""
    parts = sections(text)
    if outcome == "rejected":
        parts[CHANGED] = parts[CHANGED] or T["not_run"]
    elif task.get("auto"):  # these run with read and search tools only, see runner.command
        parts[CHANGED] = parts[CHANGED] or T["read_only"]
    parts = {s: body or UNSTATED for s, body in parts.items()}
    render = lambda p: "\n\n".join(f"## {s}\n{body}" for s, body in p.items())
    full = render(parts)
    if len(full) <= MAX_REPORT:
        return full, False
    cap = shared_cap([len(b) for b in parts.values()], MAX_REPORT - 500)  # 500: headings and the notes below
    cut = {s: b if len(b) <= cap else f"{b[:cap]}\n" + T["cut_here"].format(n=len(b) - cap) for s, b in parts.items()}
    names = T["comma"].join(s for s, b in parts.items() if len(b) > cap)
    return T["cut_notice"].format(total=len(full), limit=MAX_REPORT, names=names) + f"\n\n{render(cut)}", True


def report(task, outcome, text):
    """Put a task's result in Muse's inbox and note it on the board. A report that had to be cut is kept whole here."""
    body, cut = format_report(task, outcome, text)
    if cut:
        ensure_dirs()
        write_private(HOME / "reports" / f"{task['id']}.md", text)
    post(f"[{outcome}] {task['title']}", body, task["id"], mail=True)
    board_append(CLAUDE, f"[{outcome}] {task['title']}", f"Task {task['id']}. The result is in the inbox.")


def leave(title, body):
    """A message from Muse: note it on the board and keep a copy, so that the listening session is woken."""
    board_append(MUSE, title, body)
    with locked():
        save("messages", {"id": new_id(), "created": now().isoformat(timespec="seconds"), "title": title, "body": body})


def put_file(name, content, sha256):
    """Add a text file from Muse to the attachments folder. Never replaces, opens or runs anything."""
    name = unicodedata.normalize("NFC", name)
    if not FILE_NAME.fullmatch(name) or len(name.encode()) > 200:
        raise BridgeError("invalid file name; use a plain name ending in .md, .csv, .txt or .json, without a path")
    try:
        data = content.encode("utf-8")
    except UnicodeEncodeError:
        raise BridgeError("content is not valid text") from None
    if b"\0" in data:
        raise BridgeError("content is not plain text")
    if len(data) > MAX_FILE:
        raise BridgeError(f"file too large; the limit is {MAX_FILE} bytes")
    digest = hashlib.sha256(data).hexdigest()
    if not hmac.compare_digest(digest, sha256.lower()):
        raise BridgeError(f"sha256 does not match; received {len(data)} bytes with sha256 {digest}. Nothing was saved")
    folder = HOME / "attachments"
    with locked():
        sums = folder / "SHA256SUMS"
        known = sums.read_text(encoding="utf-8") if sums.exists() else ""
        stored = [p for p in folder.iterdir() if FILE_NAME.fullmatch(unicodedata.normalize("NFC", p.name))]
        for line in known.splitlines():
            old, file = line.split("  ", 1)
            if old == digest and file.split("_", 1)[1] == name and (folder / file).exists():
                return {"file": file, "bytes": len(data), "sha256": digest, "already_there": True}
        if len(stored) >= MAX_FILES or sum(p.stat().st_size for p in stored) + len(data) > MAX_FILES_TOTAL:
            raise BridgeError("the attachments folder is full; ask the user to clear it")
        file = f"{new_id()}_{name}"
        write_private(folder / file, content)
        write_private(sums, f"{known}{digest}  {file}\n")
        saved = hashlib.sha256((folder / file).read_bytes()).hexdigest()
    if saved != digest:
        raise BridgeError("the saved file does not match; ask the user to check the Mac")
    return {"file": file, "bytes": len(data), "sha256": saved, "already_there": False}


def waiting():
    """What the user should hear about: pending or possibly interrupted tasks, finished automatic tasks and Muse's messages."""
    return [t for t in items("tasks") if needs_user(t) or t.get("tell_user")] + items("messages")


def unannounced():
    """Return what the Claude session has not been told about, once each: pending tasks, finished automatic
    tasks and Muse's messages."""
    with locked():
        path = HOME / "announced.json"
        known = set(json.loads(path.read_text())) if path.exists() else set()
        fresh = [t for t in waiting() if t["id"] not in known]
        if fresh:
            write_private(path, json.dumps(sorted(known | {t["id"] for t in fresh})))
    return fresh


def find_claude():
    if os.environ.get("MUSE_BRIDGE_CLAUDE"):  # used by the tests
        return os.environ["MUSE_BRIDGE_CLAUDE"]
    root = Path.home() / "Library/Application Support/Claude/claude-code"
    found = list(root.glob("*/*/claude.app/Contents/MacOS/claude"))
    if not found:
        raise BridgeError("Claude Code program not found")
    return str(max(found, key=lambda p: p.stat().st_mtime))


def ack(item_id):
    with locked():
        item = load("inbox", item_id)
        item["acked"] = True
        save("inbox", item)
    return item


# --- bridge.md ---
MUSE, CLAUDE = "## Muse → Claude Code", "## Claude Code → Muse"


def board_append(section, title, body):
    """Append under one section. Text is quoted so it cannot forge headings."""
    board = Path(config()["board"])
    title = " ".join(title.split())
    quoted = "\n".join("> " + l for l in body.splitlines())
    entry = f"### [{now():%Y-%m-%d %H:%M} JST] {title}\n{quoted}\n"
    with locked():
        lines = board.read_text(encoding="utf-8").splitlines()
        if MUSE not in lines or CLAUDE not in lines:
            raise BridgeError("bridge board is missing its section headings")
        start = lines.index(section)
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
        head = "\n".join(lines[:end]).rstrip()
        tail = "\n".join(lines[end:]).strip()
        write_private(board, f"{head}\n\n{entry}" + (f"\n{tail}\n" if tail else ""))
        board.chmod(0o644)
