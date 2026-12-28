English | [简体中文](PRODUCT.zh-CN.md)

# Product

## What it does

It lets Muse, an assistant in the cloud, hand tasks to Claude Code on the user's Mac over MCP and collect the results.

- **Send a task** (`dispatch_task`): read-only tasks run by themselves if the user turned that on; the report goes to Muse and the user is told as well. A task that changes files needs the user's approval every time.
- **See how a task is going** (`task_status`, read-only): its state, when it was created, started and finished, how often it was cut off, and where the result is.
- **Inbox** (`inbox_list`, `inbox_read`, `inbox_ack`): results and messages for Muse.
- **Leave a message** (`leave_message`): written to `bridge.md` and passed on to the user.
- **Send a file** (`put_file`): small text files to one fixed folder, checked with SHA-256. It can only add. To have Claude use a file, Muse names it in a task or a message.
- **See the state of projects** (`git_status`): branch and changed files, only for the listed projects.
- **Use the browser** (`browser`, off by default): fixed steps in the ego browser.
- **Notices**: a signal email tells Muse that the inbox has something new. On the Mac, a listening session or a [duty thread](duty-thread.md) asks the user, and approves, rejects and reports with `bridgectl`.

## Who it is for

One user, and Muse acting for that user. The service runs on one Mac. It is not meant for several users.

## What it will not do

- Let Muse run scripts or commands, in the shell or in the browser.
- Let Muse search past conversations. Even the number of matches would reveal what they say.
- Let Muse approve its own tasks.
- Put requests or report text into emails.
- Imitate a person in the browser to post on a site that has a connector or an official API.
- Ship actions for particular websites. They are add-ons for your own copy: see [site-actions.md](site-actions.md).
