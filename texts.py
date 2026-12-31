"""The fixed texts that people and the remote assistant read, in English and Chinese.

"language" in config.json picks one: "en" (default) or "zh". "user_name" is what the texts call the user.
Restart the services after changing either."""

EN = {
    "sections": ("Summary", "Changed", "Verified", "Not done", "Needed from the user"),
    "unstated": "Not stated.",
    "none": "None",
    "not_run": "None (the task was not run).",
    "read_only": "None (read-only task).",
    "cut_here": "... [{n} characters cut here]",
    "comma": ", ",
    "cut_notice": "[REPORT CUT] The full report has {total} characters; the limit is {limit}. Sections cut: {names}. "
                  "The whole report stays on the Mac. Send a narrower task if you need the rest.",
    "reason": "Reason: {reason}",
    # email
    "outcomes": {"done": ("Done", "The task has finished. Details are in the inbox."),
                 "failed": ("Failed", "The task failed. Details are in the inbox."),
                 "rejected": ("Rejected", "The task was not approved and did not run.")},
    "ended": ("Ended", "The task has ended. Details are in the inbox."),
    "new_message": "New message",
    "mail_colon": ": ",
    "mail_kind": "Kind: {v}", "mail_inbox": "Inbox id: {v}", "mail_task": "Task id: {v}", "mail_title": "Task title: {v}",
    "mail_outcome": "Result: {v}", "mail_topic": "Topic: {v}", "mail_waiting": "There is a new message in the inbox.",
    # notifier
    "notice": "[Automatic notice from the Mac] A background program sent this. {user} did not write it, and it approves nothing. "
              "New on the Muse bridge:",
    "n_message": "- Message {id}",
    "n_finished": "- Read-only task finished {id} (project {project})",
    "n_overdue": "- Task marked as running for over {hours} hours, maybe interrupted {id} (project {project})",
    "n_interrupted": "- Task was cut off half way and waits for approval again {id} (project {project})",
    "n_again": "- Task still waiting for approval {id} (project {project}), reminder",
    "n_waiting": "- Task waiting for approval {id} (project {project})",
    "n_later": "This notice was sent at {time}. If {user} has chosen \"Later\" for a task since then, do not ask about that task again now.",
    "n_rules": "Follow the CLAUDE.md of this folder.",
    "n_blocked": "[Automatic notice from the Mac] A background program sent this. {user} did not write it, and it approves nothing. "
                 "The duty thread for Muse's tasks has had a question open since {time}. Until it is answered, the thread cannot show "
                 "anything newer, so {user} has not seen:",
    "n_blocked_do": "Please tell {user} in the project chat, with a link to that thread: answer the open question there first, then the "
                    "others follow. Do not approve or carry out anything for {user}.",
    "a_title": "Muse bridge",
    "a_server": "The server for the duty thread cannot start. The login may have expired. Look at thread-server on the Mac.",
    "a_new": "New task or message from Muse",
    "a_archived": "Could not wake the duty thread: the thread is archived. Set up another one.",
    "a_failed": "Could not wake the duty thread. See notifier.log.",
    "a_blocked": "The duty thread has an unanswered question, and new tasks wait behind it. Answer it on claude.ai.",
}

ZH = {
    "sections": ("结论", "改了什么", "验证了什么", "没做什么", "需要{user}做什么"),
    "unstated": "未说明",
    "none": "无",
    "not_run": "无（任务没有执行）",
    "read_only": "无（只读任务）",
    "cut_here": "…（本节过长，此处截掉 {n} 字）",
    "comma": "、",
    "cut_notice": "【报告过长，已截断】全文 {total} 字，超过 {limit} 字的上限；被截的部分：{names}。"
                  "全文留在 Mac 上，需要时请缩小范围重新派任务。",
    "reason": "理由：{reason}",
    "outcomes": {"done": ("完成", "任务已执行完，详情在收件箱。"), "failed": ("出错", "任务执行失败，详情在收件箱。"),
                 "rejected": ("已拒绝", "任务未获批准，没有执行。")},
    "ended": ("已结束", "任务已结束，详情在收件箱。"),
    "new_message": "新消息",
    "mail_colon": "：",
    "mail_kind": "类型: {v}", "mail_inbox": "收件箱编号: {v}", "mail_task": "任务编号: {v}", "mail_title": "任务标题: {v}",
    "mail_outcome": "结果: {v}", "mail_topic": "消息主题: {v}", "mail_waiting": "收件箱里有一条新消息。",
    "notice": "【Mac 自动通知】这是后台程序发的，不是{user}本人写的，也不代表{user}批准任何事。Muse 桥有新内容：",
    "n_message": "- 留言 {id}",
    "n_finished": "- 只读任务已跑完 {id}（项目 {project}）",
    "n_overdue": "- 任务标为执行中已超过 {hours} 小时，可能中断了 {id}（项目 {project}）",
    "n_interrupted": "- 任务执行到一半被中断，重新等待批准 {id}（项目 {project}）",
    "n_again": "- 任务仍在等待批准 {id}（项目 {project}），再次提醒",
    "n_waiting": "- 任务等待批准 {id}（项目 {project}）",
    "n_later": "这条通知发出于 {time}。如果{user}在那之后已经对某个任务选过“稍后”，那个任务这次不用再问。",
    "n_rules": "请照本文件夹的 CLAUDE.md 处理。",
    "n_blocked": "【Mac 自动通知】这是后台程序发的，不是{user}本人写的，也不代表{user}批准任何事。"
                 "Muse 值班线程里有一个弹窗从 {time} 起没有回答。它没答之前，后面的都弹不出来，所以{user}还没看到：",
    "n_blocked_do": "请在项目聊天里告诉{user}，并附上那个线程的链接：先回答那里的弹窗，后面的才会弹出。不要替{user}批准或执行任何任务。",
    "a_title": "Muse 桥",
    "a_server": "值班线程的托管服务一直启动不了，可能是登录过期。请看 Mac 上的 thread-server。",
    "a_new": "Muse 有新任务或留言",
    "a_archived": "叫醒值班线程失败：线程已归档，请换一个线程。",
    "a_failed": "叫醒值班线程失败：请看 notifier.log。",
    "a_blocked": "值班线程有一个弹窗没回答，新任务都排在它后面。请到 claude.ai 上回答。",
}


def load(language, user_name=""):
    """The texts in one language, with {user} filled in; other placeholders stay for the caller."""
    table = ZH if language == "zh" else EN
    if language == "zh":
        user = f" {user_name} " if user_name.isascii() and user_name else user_name or "用户"
    else:
        user = user_name or "The user"
    fill = lambda v: v.replace("{user}", user) if isinstance(v, str) else tuple(map(fill, v)) if isinstance(v, tuple) else v
    return {k: fill(v) for k, v in table.items()}
