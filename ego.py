"""Run the ego-browser program. Scripts have the user's own rights, so callers outside this Mac must never supply one."""
import os, signal, subprocess, tempfile, time
from pathlib import Path

EGO = str(Path.home() / ".local/bin/ego-browser")
DEFAULT_MS, MAX_MS = 120_000, 600_000
LIMIT = 200_000  # bytes returned per stream
WORKER = "/Contents/MacOS/ego Helper (Node)"


def _read(f):
    f.seek(0)
    data = f.read(LIMIT + 1)
    text = data[:LIMIT].decode("utf-8", "replace")
    return (text + "\n[truncated]", True) if len(data) > LIMIT else (text, False)


def _kill_worker():
    """Scripts run in a Node worker owned by the ego lite app, not in the CLI, so killing the CLI does not stop them.

    The worker is shared and respawns on the next call; this also aborts any other script running in it."""
    ps = subprocess.run(["/bin/ps", "axo", "pid=,command="], capture_output=True, text=True).stdout
    for line in ps.splitlines():
        pid, _, command = line.strip().partition(" ")
        # Match on the executable path, so a shell or editor that merely mentions the name is left alone.
        exe, found, flags = command.partition(" --type=utility ")
        if found and exe.startswith("/") and exe.endswith(WORKER) and "ego.mojom.NodeService" in flags:
            try:
                os.kill(int(pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass


def run(args, stdin="", timeout_ms=DEFAULT_MS):
    """Run ego-browser with fixed arguments; stdin carries the script, no shell is involved."""
    keep = {k: os.environ[k] for k in ("HOME", "USER", "TMPDIR", "LANG") if k in os.environ}
    env = {**keep, "PATH": f"{Path.home()}/.local/bin:/usr/bin:/bin"}
    started = time.monotonic()
    with tempfile.TemporaryFile() as src, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        src.write(stdin.encode("utf-8", "replace"))
        src.seek(0)
        p = subprocess.Popen([EGO, *args], stdin=src, stdout=out, stderr=err, env=env,
                             cwd=str(Path.home()), start_new_session=True)
        timed_out = False
        try:
            p.wait(timeout=timeout_ms / 1000)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_worker()
        finally:
            # Kill the CLI and anything left in its process group.
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
            p.wait()
        stdout, cut_out = _read(out)
        stderr, cut_err = _read(err)
    return {"exit_code": p.returncode, "timed_out": timed_out, "duration_ms": int((time.monotonic() - started) * 1000),
            "stdout": stdout, "stderr": stderr, "truncated": cut_out or cut_err}
