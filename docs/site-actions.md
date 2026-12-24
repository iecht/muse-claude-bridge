English | [简体中文](site-actions.zh-CN.md)

# Adding restricted actions for one website

The generic steps can open, read, click and type, but that does not mean a given write has been verified: try it on your own machine first. If a task on some site is unreliable with those, you can have the coding agent on your own machine add a few dedicated actions. No ready-made actions are shipped here, only the method and a prompt to adapt.

## Principles

1. **Start from a list of needs.** Ask the remote assistant which abilities it actually used, and build only those.
2. **Fixed actions, no scripts.** The remote side passes parameters; the logic lives in code on your machine.
3. **Hard-code the scope.** One domain, a fixed set of things to read and kinds of change, strictly validated parameters.
4. **Separate reads from writes.** Cap writes, log them, stop on failure, and leave them out if you can.
5. **Code changes need your approval.** Queue the job with `dispatch_task` and read the consequences on the Mac before agreeing.
6. **Respect the site.** Work only with your own account's data, read the terms first, and never bypass CAPTCHAs or access limits.

## Prompt template

> I want the remote assistant to do `<task>` on `<site>`. First list where the generic browser steps cannot do it or are unreliable.
> Design fixed actions for those points only. For each, say what it reads, what it changes, its parameters, its limits and its risks.
> Do not open up arbitrary scripts or requests. Wait for my approval of the design, then implement it and verify without changing anything in the account.

## Where to change

`browser.py`: register the action and its parameters in `Step`, list required fields in `NEEDS`, and implement it where the script dispatches steps. `server.py`: describe it in the `browser` tool's text.
