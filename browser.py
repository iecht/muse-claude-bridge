"""Let Muse operate the ego browser, and nothing else on the Mac.

ego-browser runs Node.js scripts with the user's own rights, so Muse never supplies one. It sends a list of
steps from a fixed set; they reach the script below as data. Files, programs, uploads, page scripts, the
clipboard and addresses inside the user's own network are not offered.

Site-specific steps are not included; docs/site-actions.md describes how to add your own."""
import json, secrets, tempfile
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

import core
import ego

PREFIX = "Muse: "  # Muse only reaches task spaces it created itself
MAX_STEPS = 20
NEEDS = {"goto": ["url"], "click": ["target"], "double_click": ["target"], "hover": ["target"], "fill": ["target", "text"],
         "select": ["target", "text"], "wait_for": ["target"], "press": ["key"], "type": ["text"],
         "click_at": ["x", "y"], "scroll": ["dy"]}
Key = Literal["Enter", "Tab", "Shift+Tab", "Escape", "Backspace", "Delete", "Space", "ArrowUp", "ArrowDown", "ArrowLeft",
              "ArrowRight", "Home", "End", "PageUp", "PageDown", "ControlOrMeta+A"]  # no paste: it would expose the clipboard


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["goto", "snapshot", "text", "links", "screenshot", "click", "double_click", "hover", "fill", "select", "press",
                    "type", "click_at", "scroll", "wait_for", "accept_dialog", "dismiss_dialog", "new_page", "close_page"]
    page: Annotated[str, Field(pattern=r"^p[0-9]{1,3}$")] = "p1"
    url: Annotated[str, Field(max_length=4000)] | None = None
    target: Annotated[str, Field(min_length=1, max_length=1000)] | None = None
    text: Annotated[str, Field(max_length=20_000)] | None = None
    key: Key | None = None
    x: Annotated[int, Field(ge=0, le=20_000)] | None = None
    y: Annotated[int, Field(ge=0, le=20_000)] | None = None
    dy: Annotated[int, Field(ge=-20_000, le=20_000)] | None = None
    full_page: bool = False
    gone: bool = False


SCRIPT = r"""
const LIMIT = 60000;
const dns = await import("node:dns/promises");
const net = await import("node:net");

const blocked = new net.BlockList();
for (const [ip, bits] of [["0.0.0.0", 8], ["10.0.0.0", 8], ["100.64.0.0", 10], ["127.0.0.0", 8], ["169.254.0.0", 16],
  ["172.16.0.0", 12], ["192.168.0.0", 16], ["224.0.0.0", 4], ["240.0.0.0", 4]]) blocked.addSubnet(ip, bits, "ipv4");
for (const [ip, bits] of [["::", 127], ["fc00::", 7], ["fe80::", 10], ["ff00::", 8]]) blocked.addSubnet(ip, bits, "ipv6");
const own = (ip) => blocked.check(ip, net.isIPv6(ip) ? "ipv6" : "ipv4");

async function check(address) {
  const url = new URL(address);
  if (url.href === "about:blank") return;
  if (!["http:", "https:"].includes(url.protocol)) throw new Error("only http and https pages are allowed");
  const host = url.hostname.replace(/^\[|\]$/g, "").replace(/\.$/, "").toLowerCase();
  const local = "addresses inside the user's own network are not allowed";
  if (net.isIP(host)) { if (own(host)) throw new Error(local); return; }
  if (!host.includes(".") || /\.(localhost|local|internal|lan|home|arpa|ts\.net)$/.test(host)) throw new Error(local);
  const found = await dns.lookup(host, { all: true }).catch(() => []);
  if (found.some((a) => own(a.address))) throw new Error(local);
}

async function guard(page) {  // clicks and redirects can lead anywhere, so look again before reading or acting
  try { await check(await page.url()); }
  catch (e) { await page.goto("about:blank").catch(() => {}); throw new Error("page closed: " + e.message); }
}

async function open() {
  const entry = (await listTaskSpaces()).find((s) => s.name === INPUT.space);
  if (!entry) return createTaskSpace(INPUT.space);
  if (entry.ownership === "user") return claimTaskSpace(INPUT.space);
  if (entry.ownership === "agentDelegatedToUser") {
    if (!INPUT.resume) throw new Error("the user has control of this space; use resume=true only after the user says they are done");
    return takeOverTaskSpace(INPUT.space);
  }
  return useTaskSpace(INPUT.space);
}

const cut = (s) => (s.length > LIMIT ? s.slice(0, LIMIT) + "\n[truncated]" : s);
const READS = ["snapshot", "text", "links", "screenshot"];
const results = [];
let shots = 0, error = null, task;

async function run(s) {
  if (s.action === "new_page") return { page: (await task.newPage()).label };
  const page = task.page(s.page);
  if (s.action === "close_page") { await page.close(); return {}; }
  if (s.action === "accept_dialog") { await page.acceptDialog(s.text ?? undefined); return {}; }
  if (s.action === "dismiss_dialog") { await page.dismissDialog(); return {}; }
  if (s.action === "goto") {
    await check(s.url);
    await page.goto(s.url, { timeout: 30000 });
    await guard(page);
    return { url: await page.url(), title: await page.title() };
  }
  await guard(page);
  let out = {};
  switch (s.action) {
    case "snapshot": out = { snapshot: cut(String(await page.snapshot({ scope: s.full_page ? "full_page" : "only_within_viewport" }))) }; break;
    case "text": out = { text: cut(await page.evaluate((css) => (css ? [...document.querySelectorAll(css)] : [document.body])
      .map((n) => n?.innerText ?? "").join("\n---\n"), s.target ?? null)) }; break;
    case "links": out = { links: await page.evaluate((css) => [...document.querySelectorAll(css ? `:is(${css}) a[href]` : "a[href]")]
      .slice(0, 300).map((a) => ({ text: a.innerText.trim().slice(0, 200), href: a.href.slice(0, 1000) })), s.target ?? null) }; break;
    case "screenshot": {
      if (shots >= 3) throw new Error("at most 3 screenshots per call");
      await page.screenshot({ path: `${INPUT.dir}/${shots}.png`, fullPage: s.full_page });
      out = { screenshot: shots++ }; break;
    }
    case "click": await page.click(s.target); break;
    case "double_click": await page.dblclick(s.target); break;
    case "hover": await page.hover(s.target); break;
    case "fill": await page.fill(s.target, s.text); break;
    case "select": await page.selectOption(s.target, s.text); break;
    case "press": await (s.target ? page.press(s.target, s.key) : page.keyboard.press(s.key)); break;
    case "type": await page.keyboard.insertText(s.text); break;
    case "click_at": await page.mouse.click(s.x, s.y); break;
    case "scroll": await page.mouse.wheel(0, s.dy); break;
    case "wait_for": await page.waitForSelector(s.target, { timeout: 15000, state: s.gone ? "hidden" : "visible" }); break;
    default: throw new Error("unknown action");
  }
  if (READS.includes(s.action)) await guard(page);  // it may have moved while being read; then return nothing
  return out;
}

let at = -1;
try {
  task = await open();
  for (const s of INPUT.steps) { at++; results.push({ action: s.action, ...(await run(s)) }); }
  at = -1;
  if (INPUT.then === "hand_to_user") await task.handOff();
  if (INPUT.then === "finish") await task.finish({ keep: [] });
} catch (e) {
  error = (at >= 0 ? `step ${at + 1} (${INPUT.steps[at].action}): ` : "") + String(e?.message ?? e).slice(0, 1500);
}
let pages = [];
if (task && INPUT.then === "keep_open") {
  try { pages = (await task.tabs()).map((t) => ({ page: t.label, title: t.title, url: t.url, active: t.active })); } catch {}
}
console.log(INPUT.mark + JSON.stringify({ results, error, pages }));
"""


def check(steps):
    for n, s in enumerate(steps, 1):
        missing = [f for f in NEEDS.get(s.action, []) if getattr(s, f) is None]
        if missing:
            raise core.BridgeError(f"step {n} ({s.action}) needs: {', '.join(missing)}")


def script(data):
    # json.dumps twice gives an ASCII-only string literal, so nothing in the data can become code.
    return f"const INPUT = JSON.parse({json.dumps(json.dumps(data))});\n{SCRIPT}"


def run(space, steps, then="keep_open", resume=False, timeout_ms=ego.DEFAULT_MS):
    """Return (result, PNG screenshots)."""
    check(steps)
    mark = f"<{secrets.token_hex(12)}>"
    with tempfile.TemporaryDirectory() as d:
        r = ego.run(["nodejs"], script({"space": PREFIX + space, "steps": [s.model_dump() for s in steps], "then": then,
                                        "resume": resume, "dir": d, "mark": mark}), timeout_ms)
        line = next((l for l in (r["stdout"] + "\n" + r["stderr"]).splitlines() if l.startswith(mark)), None)
        if line is None:
            why = "timed out" if r["timed_out"] else "output too large" if r["truncated"] else "the browser gave no result"
            return {"results": [], "error": why, "pages": []}, []
        shots = [p.read_bytes() for p in sorted(Path(d).glob("*.png"))]
    return json.loads(line[len(mark):]), shots
