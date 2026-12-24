"""Shared storage for the Muse <-> Claude Code bridge."""
import fcntl, hashlib, hmac, json, os, re, secrets, tempfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

HOME = Path(os.environ.get("MUSE_BRIDGE_HOME", Path.home() / ".local/share/muse-bridge/state"))
JST = timezone(timedelta(hours=9))
ID_RE = re.compile(r"^[a-z0-9-]{6,40}$")
MAX_PENDING = 20
AUTO_PER_HOUR = 6
DEFAULTS = {
    "port": 8765,
    "public_hosts": [],       # tunnel hostnames, e.g. ["bridge.example.com"]
    "auto_read_only": False,  # run read-only tasks without approval
    "browser": False,         # let Muse operate the ego browser with fixed steps (see browser.py)
    "notify_email": "",       # where to send notices about new inbox messages; empty turns them off
    "projects": {},           # name -> absolute path; the only folders Muse can name
    "board": str(Path.home() / "Library/Application Support/MUSE/bridge.md"),
}


class BridgeError(ToolError):
    """An error that is safe to show to the remote caller."""


def now():
    return datetime.now(JST)


def ensure_dirs():
    for d in (HOME, HOME / "tasks", HOME / "inbox", HOME / "messages", HOME / "logs"):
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


def claim_task(task_id, status, only="pending_approval"):
    """Move a task out of its waiting state exactly once."""
    with locked():
        task = load("tasks", task_id)
        if task["status"] != only:
            raise BridgeError(f"task is already {task['status']}")
        task["status"] = status
        save("tasks", task)
    return task


def post(title, body, task_id=None, mail=False):
    """Leave a message for Muse. With mail=True the server also emails a notice (see mailer.py)."""
    with locked():
        item = {"id": new_id(), "created": now().isoformat(timespec="seconds"),
                "title": title, "body": body, "task_id": task_id, "acked": False}
        if mail and config()["notify_email"]:
            item["mail"] = {"status": "pending", "tries": 0, "at": item["created"]}
        save("inbox", item)
    return item


def report(task, outcome, body):
    """Put a task's result in Muse's inbox and note it on the board."""
    post(f"[{outcome}] {task['title']}", body[:20000], task["id"], mail=True)
    board_append(CLAUDE, f"[{outcome}] {task['title']}", f"Task {task['id']}. Full result is in the inbox.")


def leave(title, body):
    """A message from Muse: note it on the board and keep a copy, so that the listening session is woken."""
    board_append(MUSE, title, body)
    with locked():
        save("messages", {"id": new_id(), "created": now().isoformat(timespec="seconds"), "title": title, "body": body})


def unannounced():
    """Return pending tasks and Muse's messages that the Claude session has not been told about, once each."""
    with locked():
        path = HOME / "announced.json"
        known = set(json.loads(path.read_text())) if path.exists() else set()
        waiting = [t for t in items("tasks") if t["status"] == "pending_approval"] + items("messages")
        fresh = [t for t in waiting if t["id"] not in known]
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
