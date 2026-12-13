"""Run the layout check's units over several processes, on this Mac and on others over ssh, and merge the results.

One worker is one process of check_layout.py --worker: it reads a unit (a JSON line), runs it and answers with a
JSON line. Workers take the next unit as they finish one, so a fast or idle machine does more. A remote host gets
a copy of this checkout under ~/.cache/hf-layout/ (rsync; removed afterwards, a seed is kept to make the next
copy quick). A host that does not answer, lacks uv or Playwright's browsers, or is heavily loaded is left out and
said so; its share goes to the others, and so do the units of a worker that dies.

Nothing is checked less than in one process: the same units, all of them. A unit that got stuck (a step timed out,
which a loaded machine does) is run once more; findings of layout are never retried.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shlex
import socket
import subprocess
import sys
import threading
import time
import uuid
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAYWRIGHT = "playwright==1.65.2"
REMOTE = ".cache/hf-layout"
PATHS = 'export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"; '
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=15"]
UNIT_LIMIT = 900  # seconds: a worker that says nothing for this long is ended (its own process only)
# Probe a machine: cores, load, and whether both browsers start.
PROBE = (
    "import os, socket; from playwright.sync_api import sync_playwright\n"
    "with sync_playwright() as p:\n"
    "    p.chromium.launch().close(); p.webkit.launch().close()\n"
    "print(os.cpu_count(), os.getloadavg()[1], socket.gethostname())\n"
)


def label(unit: dict) -> str:
    """A short name of a unit."""
    args = {k: (f"{len(v)} pages from {v[0]}" if k == "urls" else v) for k, v in unit["args"].items() if v is not None}
    return f"{unit['kind']} {' '.join(f'{k}={v}' for k, v in args.items())}".strip()


def stuck(result: dict) -> bool:
    """Did the unit not get through, as opposed to finding something?"""
    return result["crashed"] or "stuck" in result["output"]


def work(check: object) -> int:
    """The worker: units on stdin, results on stdout."""
    out = sys.stdout
    server, base = check.serve()
    try:
        with check.sync_playwright() as pw:
            for line in sys.stdin:
                unit = json.loads(line)
                said, started = io.StringIO(), time.monotonic()
                views = errors = warnings = 0
                crashed = False
                with contextlib.redirect_stdout(said):
                    try:
                        views, errors, warnings = check.run_unit(pw, base, unit)
                    except Exception as error:  # noqa: BLE001  (a unit that fails is an error of the run)
                        crashed, errors = True, 1
                        print(f"{label(unit)}: did not finish: {type(error).__name__}: {str(error).splitlines()[0][:200]}")
                result = {"views": views, "errors": errors, "warnings": warnings, "crashed": crashed,
                          "output": said.getvalue(), "seconds": time.monotonic() - started}
                out.write("@@result " + json.dumps(result) + "\n")
                out.flush()
    finally:
        server.shutdown()
    return 0


def jobs_for(wanted: str | None, name: str, cores: int, load: float) -> int:
    """Processes for a machine: what was asked, else its idle cores, a quarter of all at least and half at most."""
    if wanted:
        if wanted.isdigit():
            return int(wanted)
        table = dict(x.split("=", 1) for x in wanted.split(","))
        if name in table:
            return int(table[name])
    least = max(2, cores // 4)
    return max(least, min(cores // 2, int(cores - load)))


class Machine:
    """This Mac, or one reached over ssh."""

    def __init__(self, name: str, run_id: str) -> None:
        self.name = name
        self.dir = f"{REMOTE}/runs/{run_id}"
        self.jobs = 0
        self.why = ""
        self.broken = False

    def command(self) -> list[str]:
        """The worker's command."""
        run = ["uv", "run", "--quiet", "--with", PLAYWRIGHT, "python", "tools/check_layout.py", "--worker"]
        if self.name == "local":
            return run
        return [*SSH, self.name, f"{PATHS}cd {self.dir} && PYTHONDONTWRITEBYTECODE=1 {shlex.join(run)}"]

    def ssh(self, script: str, limit: int = 120) -> subprocess.CompletedProcess[str]:
        """Run a shell script there."""
        return subprocess.run([*SSH, self.name, PATHS + script], capture_output=True, text=True, timeout=limit, check=False)

    def prepare(self, wanted: str | None) -> None:
        """Probe the machine and give it the checkout; sets jobs (0: left out, `why` says why)."""
        try:
            if self.name == "local":
                self.jobs = jobs_for(wanted, self.name, os.cpu_count() or 4, os.getloadavg()[1])
                return
            probe = self.ssh(f"uv run --quiet --with {PLAYWRIGHT} python -c {shlex.quote(PROBE)}", 180)
            if probe.returncode:
                self.why = (probe.stderr.strip().splitlines() or ["no answer"])[-1][:160]
                return
            cores, load, host = probe.stdout.split()
            if host == socket.gethostname():
                self.why = "this Mac"
                return
            if float(load) > 2.5 * int(cores) and not wanted:
                self.why = f"loaded ({load} on {cores} cores)"
                return
            # A clone of the last run's copy (APFS: instant), so that only what changed travels. Not rsync's
            # --link-dest: the other side runs out of open files with it.
            run = self.dir.removeprefix(REMOTE + "/")
            self.ssh(f"mkdir -p {REMOTE}/runs && cd {REMOTE} && find runs -mindepth 1 -maxdepth 1 -mtime +1 -exec rm -rf {{}} + ; "
                     f"if [ -d seed ]; then cp -cR seed {run}; else mkdir {run}; fi")
            copied = subprocess.run(
                ["rsync", "-a", "--delete", "--exclude=.git", "--exclude=__pycache__", "--exclude=node_modules",
                 "-e", shlex.join(SSH), f"{ROOT}/", f"{self.name}:{self.dir}/"],
                capture_output=True, text=True, timeout=600, check=False,
            )
            if copied.returncode:
                self.why = "copy failed: " + (copied.stderr.strip().splitlines() or ["?"])[0][:160]
                self.ssh(f"rm -rf {self.dir}")
                return
            self.jobs = jobs_for(wanted, self.name, int(cores), float(load))
        except (subprocess.TimeoutExpired, ValueError) as error:
            self.why = str(error)[:160]

    def clean(self) -> None:
        """Keep this run's copy as the seed of the next, and remove the run."""
        if self.name != "local":
            run = self.dir.removeprefix(REMOTE + "/")
            old = "seed." + run.split("/")[-1]
            with contextlib.suppress(subprocess.TimeoutExpired):
                self.ssh(f"cd {REMOTE} && {{ mv seed {old} 2>/dev/null; [ -e seed ] || mv {run} seed; rm -rf {run} {old}; }}")


class Queue:
    """The units still to do, the longest first as far as the last run tells."""

    def __init__(self, units: list[dict]) -> None:
        self.times_file = Path.home() / REMOTE / "times.json"
        try:
            self.times = json.loads(self.times_file.read_text())
        except (OSError, ValueError):
            self.times = {}
        guess = {"listen": 40, "shorts_matrix": 90, "shorts": 40, "declutter": 30, "bar": 40}
        units = sorted(units, key=lambda u: -self.times.get(label(u), guess.get(u["kind"], 20)))
        self.lock = threading.Condition()
        self.waiting = deque((u, 0) for u in units)
        self.open = len(units)
        self.total = len(units)
        self.results: list[tuple[dict, dict, str]] = []

    def take(self) -> tuple[dict, int] | None:
        """The next unit, or None when all are answered."""
        with self.lock:
            while not self.waiting and self.open:
                self.lock.wait(1)
            return self.waiting.popleft() if self.open else None

    def back(self, unit: dict, tries: int, why: str, *, count: bool) -> None:
        """A unit whose worker died: to another. A death on a remote host drops the host, not the unit; three deaths
        here and the unit counts as failed."""
        with self.lock:
            if tries < 2 or not count:
                self.waiting.appendleft((unit, tries + count))
                self.lock.notify_all()
                return
        self.done(unit, {"views": 0, "errors": 1, "warnings": 0, "crashed": True, "seconds": 0,
                         "output": f"{label(unit)}: did not finish: {why}\n"}, "-")

    def done(self, unit: dict, result: dict, where: str) -> None:
        """An answer."""
        with self.lock:
            self.results.append((unit, result, where))
            self.open -= 1
            if result["output"]:
                sys.stdout.write("".join(f"[{where}] {x}\n" for x in result["output"].splitlines()))
            if len(self.results) % 25 == 0:
                sys.stdout.write(f"... {len(self.results)} of {self.total} units\n")
            sys.stdout.flush()
            self.lock.notify_all()


def serve_queue(machine: Machine, queue: Queue) -> None:
    """One worker on one machine, until the queue is empty."""
    deaths = 0
    proc: subprocess.Popen[str] | None = None
    while not machine.broken and (got := queue.take()) is not None:
        unit, tries = got
        if proc is None or proc.poll() is not None:
            proc = subprocess.Popen(machine.command(), cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        watchdog = threading.Timer(UNIT_LIMIT, proc.kill)
        watchdog.start()
        result = None
        try:
            proc.stdin.write(json.dumps(unit) + "\n")
            proc.stdin.flush()
            for line in proc.stdout:
                if line.startswith("@@result "):
                    result = json.loads(line.removeprefix("@@result "))
                    break
        except OSError:
            pass
        finally:
            watchdog.cancel()
        if result is None:
            proc.kill()
            proc = None
            deaths += 1
            here = machine.name == "local"
            queue.back(unit, tries, f"its worker on {machine.name} ended", count=here)
            if not here:
                machine.broken = True
                sys.stdout.write(f"{machine.name}: a worker ended early; the host is left out from here on\n")
            elif deaths >= 3:
                sys.stdout.write(f"{machine.name}: a worker gave up after {deaths} deaths\n")
                break
            continue
        if stuck(result) and tries == 0:
            sys.stdout.write(f"[{machine.name}] {label(unit)}: stuck, run once more: {result['output'].strip().splitlines()[-2:]}\n")
            with queue.lock:
                queue.waiting.appendleft((unit, 1))
                queue.lock.notify_all()
            continue
        queue.done(unit, result, machine.name)
    if proc is not None:
        with contextlib.suppress(OSError):
            proc.stdin.close()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()


def coordinate(check: object, units: list[dict], args: object) -> int:
    """Run the units on the machines and merge: the same summary and exit code as one process."""
    started = time.monotonic()
    run_id = f"{time.strftime('%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    hosts = [] if args.shots else [h for h in args.hosts.split(",") if h]
    machines = [Machine(name, run_id) for name in ["local", *hosts]]
    queue = Queue(units)
    threads: list[threading.Thread] = []
    lock = threading.Lock()

    def join_in(machine: Machine) -> None:
        machine.prepare(args.jobs)
        if not machine.jobs:
            sys.stdout.write(f"{machine.name}: left out, {machine.why or 'no jobs'}\n")
            return
        sys.stdout.write(f"{machine.name}: {machine.jobs} processes, after {time.monotonic() - started:.0f} s\n")
        sys.stdout.flush()
        mine = [threading.Thread(target=serve_queue, args=(machine, queue)) for _ in range(min(machine.jobs, len(units)))]
        with lock:
            threads.extend(mine)
        for t in mine:
            t.start()

    joiners = [threading.Thread(target=join_in, args=(m,)) for m in machines]
    try:
        for j in joiners:
            j.start()
        for j in joiners:
            j.join()
        for t in list(threads):
            t.join()
        if queue.open:  # every remote gave up after the local workers were through: finish here
            here = machines[0]
            here.jobs = here.jobs or 2
            serve_queue(here, queue)
    finally:
        for machine in machines:
            if machine.jobs:
                machine.clean()
    missing = queue.total - len(queue.results)
    views = sum(r["views"] for _, r, _ in queue.results)
    errors = sum(r["errors"] for _, r, _ in queue.results) + missing
    warnings = sum(r["warnings"] for _, r, _ in queue.results)
    with contextlib.suppress(OSError):
        queue.times_file.parent.mkdir(parents=True, exist_ok=True)
        queue.times.update({label(u): round(r["seconds"], 1) for u, r, _ in queue.results if not r["crashed"]})
        queue.times_file.write_text(json.dumps(queue.times))
    by = {m: sum(1 for *_, w in queue.results if w == m) for m in {w for *_, w in queue.results}}
    if missing:
        sys.stdout.write(f"{missing} units were not run\n")
    sys.stdout.write(
        f"layout: {queue.total} units ({', '.join(f'{k} {v}' for k, v in sorted(by.items()))}), "
        f"{sum(r['seconds'] for _, r, _ in queue.results):.0f} s of work in {time.monotonic() - started:.0f} s\n"
        f"layout: {views} page views, {errors} problems, {warnings} warnings\n"
    )
    return 1 if errors else 0
