"""Test the browser tool against the real ego browser. Uses public example pages only."""
import concurrent.futures as cf, json, os, tempfile
from pathlib import Path

os.environ["MUSE_BRIDGE_HOME"] = str(Path(tempfile.mkdtemp()) / "state")
from pydantic import ValidationError  # noqa: E402
import browser, core, ego  # noqa: E402

S = lambda action, **k: browser.Step(action=action, **k)
go = lambda space, *steps, **k: browser.run(space, list(steps), **{"then": "finish", **k})


def reading():
    r, shots = go("test read", S("goto", url="https://httpbin.org/html"), S("snapshot"), S("text"), S("text", target="h1"), S("screenshot"),
                  S("goto", url="https://httpbin.org/links/3"), S("links"))
    assert r["error"] is None, r
    got = r["results"]
    assert "Moby-Dick" in got[1]["snapshot"] and got[3]["text"] == "Herman Melville - Moby-Dick" and len(got[2]["text"]) > 1000, r
    assert got[6]["links"][0]["href"].startswith("https://httpbin.org/links/"), r
    assert len(shots) == 1 and shots[0][:4] == b"\x89PNG"


def acting():
    form = "https://httpbin.org/forms/post"
    r, _ = go("test act", S("goto", url=form), S("fill", target="input[name=custname]", text="甲\"); process.exit(1) //`${1}"),
              S("press", key="Tab"), S("type", text="123"), S("scroll", dy=200), then="keep_open")
    assert r["error"] is None and r["pages"][0]["page"] == "p1", r
    r, _ = go("test act", S("snapshot", full_page=True), S("new_page"), S("close_page", page="p2"))  # the space continues
    assert r["error"] is None and "process.exit(1)" in r["results"][0]["snapshot"], r


def blocked():
    urls = ["file:///etc/hosts", "http://127.0.0.1:8765/", "http://localhost:8787/", "http://2130706433/", "http://192.168.1.1/", "http://[::1]/",
            "http://[::ffff:127.0.0.1]/", "http://nas.internal/", "https://my-mac.example-tailnet.ts.net/", "http://100.100.100.100/", "chrome://settings",
            "javascript:alert(1)", "data:text/html,x", "http://localtest.me/"]
    for u in urls:
        r, _ = go("test block", S("goto", url=u), S("text"), then="keep_open")
        assert r["error"] and "not allowed" in r["error"] or "only http" in (r["error"] or ""), (u, r)
        assert r["results"] == [], (u, r)
    go("test block")


def redirected():
    """A page that ends up on a local address after the first check must not be read or acted on."""
    go("test moved", S("goto", url="https://example.com"), then="keep_open")
    move = 'const t = await useTaskSpace("Muse: test moved"); await t.page("p1").goto("http://127.0.0.1:8765/"); console.log(await t.page("p1").url())'
    assert "127.0.0.1" in str(ego.run(["nodejs"], move, 30_000))
    for step in (S("text"), S("screenshot"), S("click", target="body")):
        r, shots = go("test moved", step, then="keep_open")
        if step.action == "text":
            assert "not allowed" in (r["error"] or "") and r["results"] == [], r
            assert r["pages"][0]["url"] == "about:blank", r
        assert not shots or step.action == "screenshot"
    go("test moved")


def refused():
    for bad in [dict(action="evaluate", text="1"), dict(action="upload"), dict(action="press", key="ControlOrMeta+V"),
                dict(action="goto", url="https://example.com", script="x"), dict(action="click", target="a", page="p1`")]:
        try: browser.Step(**bad)
        except ValidationError: continue
        raise AssertionError(bad)
    try: browser.run("x", [S("click")])
    except core.BridgeError: pass
    else: raise AssertionError("missing target accepted")
    text = browser.script({"space": "\"); evil() //\u2028\n`"})
    assert text.splitlines()[0].isascii() and json.loads(json.loads(text.splitlines()[0][len("const INPUT = JSON.parse("):-2]))["space"].startswith('"); evil')


with cf.ThreadPoolExecutor(5) as pool:
    jobs = {pool.submit(f): f.__name__ for f in (reading, acting, blocked, redirected, refused)}
    failed = 0
    for j in cf.as_completed(jobs):
        e = j.exception(); failed += e is not None
        print(("FAIL " if e else "ok   ") + jobs[j], repr(e)[:900] if e else "")
raise SystemExit(failed)
