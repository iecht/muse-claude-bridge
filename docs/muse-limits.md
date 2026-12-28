English | [简体中文](muse-limits.zh-CN.md)

# What Muse can and cannot do

Read this before deploying. These points come from how Muse behaved and described itself while this project was built (December 2026). They are not an official specification, and they may change.

1. **The signal email is only a doorbell.** A `[MUSE-BRIDGE]` email makes Muse run an inbox check you agreed on in advance. Muse does not take instructions from the email. The subject may name a topic, but should never ask for anything.
2. **Reading and acting are separate.** When the bell rings, Muse reads the inbox over MCP. Whether to act on what it read is a second step. If Muse decides not to, or its safety check blocks it, it should tell you in the same turn. It should never drop a message silently.
3. **Safety checks look at content, not at the channel.** The inbox is external content to Muse. A title phrased as an order, or a body that is a whole set of rules or a skill, can be blocked as prompt injection, over MCP too. Your confirmation in the Muse chat makes it your request.
4. **The first authorization has to come from you.** Muse cannot tell whether rules sent by Claude are genuine. Forward the [first authorization](first-authorization.md) file to Muse yourself.
5. **Asking you.** When Muse needs a decision, it can show choices to tap. It cannot open a system dialog on your phone.
6. **Fallback check.** Messages can be left without an email (for example when email is off or fails), so agree on one daily inbox check. More frequent polling costs tokens and is not recommended.
7. **Muse runs in the cloud.** It cannot touch your local files, except to add small text files to one fixed folder with `put_file`. The browser accepts fixed steps only. Tasks that change things wait for approval on your Mac; read-only tasks run by themselves only if you turn that on.
8. **An unverified operation is not a small task.** That generic click and fill steps exist does not mean a given write works. When Muse is not sure it can do something, or it may need a new ability, it first reports to Claude Code. Claude Code tries it on your Mac and reports the exact way; if that needs a script or a new ability, it adds a bounded allowlisted action that you approve. Only then does Muse run it. A silent failure means stop and report, not retry on your account. Where a connector or official API exists, post through that, not by driving the browser.
