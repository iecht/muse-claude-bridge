"""Email Muse when a task ends or a message is left for it, so it does not have to poll the inbox.

The email is only a signal: the kind of message, its ids, its title and, for a task, a fixed one-line outcome. Reports and requests stay in the inbox, because they may
quote the user's files, the mail goes through a third party (QQ Agent Mail), and Muse must not act on email text."""
import os, subprocess, threading
from datetime import datetime, timedelta

import core

AGENTLY = os.environ.get("MUSE_BRIDGE_AGENTLY", os.path.expanduser("~/.local/bin/agently-cli"))
WORKSPACE = "claude"             # the login is stored under this workspace
PER_DAY = 20                     # keep well under the mail account's daily limit
RETRY_MINUTES = [1, 5, 15, 60, 180]


def deliver(to, subject, body):
    env = {**os.environ, "AGENTLY_WORKSPACE": WORKSPACE, "AGENTLY_CLI_NO_UPDATE_NOTIFIER": "1"}
    r = subprocess.run([AGENTLY, "message", "+send", "--to", to, "--subject", subject, "--body", body,
                        "--body-format", "plain", "--confirmed"], capture_output=True, text=True, timeout=30, env=env)
    if r.returncode:
        raise RuntimeError(f"exit {r.returncode}: {' '.join((r.stdout + r.stderr).split())[:300]}")


OUTCOMES = {"done": ("完成", "任务已执行完，详情在收件箱。"), "failed": ("出错", "任务执行失败，详情在收件箱。"),
            "rejected": ("已拒绝", "任务未获批准，没有执行。")}


def compose(item):
    """A bare signal: what happened, the title and the ids. Muse's safety check blocks mail that tells it to do
    things, so the text only states facts: a message title names its topic and asks for nothing."""
    if item["task_id"]:
        outcome, _, title = " ".join(item["title"].split()).partition("] ")
        kind, summary = OUTCOMES.get(outcome.lstrip("["), ("已结束", "任务已结束，详情在收件箱。"))
        subject = f"[MUSE-BRIDGE] {kind}：{title[:80]} {item['task_id']}"
        lines = [f"任务编号: {item['task_id']}", f"任务标题: {title}", f"结果: {summary}"]
    else:
        kind, topic = "新消息", " ".join(item["title"].split())
        lines = [f"消息主题: {topic}", "结果: 收件箱里有一条新消息。"]
        subject = f"[MUSE-BRIDGE] {kind}：{topic[:80]} {item['id']}"
    return subject, "\n".join([f"类型: {kind}", f"收件箱编号: {item['id']}", *lines]) + "\n"


def update(item_id, **changes):
    """Change only the mail state; Muse may have acked the message meanwhile."""
    with core.locked():
        item = core.load("inbox", item_id)
        item["mail"] = {**item["mail"], **changes}
        core.save("inbox", item)


def step(log):
    """Send the oldest email that is due. Return True if one was tried."""
    to = core.config()["notify_email"]
    if not to:
        return False
    now, inbox = core.now(), core.items("inbox")
    day_ago = now - timedelta(days=1)
    if sum(datetime.fromisoformat(i["mail"]["at"]) > day_ago for i in inbox
           if i.get("mail", {}).get("status") == "sent") >= PER_DAY:
        return False  # the rest go out as the day's count drops
    item = next((i for i in inbox if i.get("mail", {}).get("status") == "pending"
                 and datetime.fromisoformat(i["mail"]["at"]) <= now), None)
    if not item:
        return False
    if item["acked"]:
        update(item["id"], status="skipped")
        return True
    tries = item["mail"]["tries"]
    try:
        deliver(to, *compose(item))
    except Exception as e:
        log.warning("mail %s failed: %s: %s", item["id"], type(e).__name__, str(e)[:300] if isinstance(e, RuntimeError) else "")
        if tries < len(RETRY_MINUTES):
            update(item["id"], tries=tries + 1, at=(now + timedelta(minutes=RETRY_MINUTES[tries])).isoformat(timespec="seconds"))
        else:
            update(item["id"], status="failed", tries=tries + 1)
    else:
        update(item["id"], status="sent", tries=tries + 1, at=now.isoformat(timespec="seconds"))
        log.info("mail %s sent", item["id"])
    return True


def start(log):
    def loop():
        pause = threading.Event()
        while True:
            try:
                busy = step(log)
            except Exception:
                log.exception("mailer failed"); busy = False
                pause.wait(30)
            if not busy:
                pause.wait(3)
    threading.Thread(target=loop, daemon=True, name="mailer").start()
