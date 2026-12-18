"""Run external backup/restore tools and measure them.

What is measured, and how (chosen to be exact and identical for both DBMSs):
  * seconds             - wall clock, including fsync of the backup output when
                          `durable_path` is given (a backup only counts once on disk)
  * client_cpu_seconds  - user+system CPU of the tool pipeline, from the OS's
                          per-child accounting (getrusage RUSAGE_CHILDREN), exact
                          even for runs shorter than any sampling interval
  * client_peak_rss_mb  - peak resident memory of the pipeline, sampled every
                          50 ms (None if the run ended before the first sample)
  * server_cpu_seconds  - CPU consumed by mysqld / mongod during the run, from
                          `ps -o time=` before/after (works for mysqld, which runs
                          as another OS user that psutil may not inspect)

stderr goes to temporary files (not pipes) so a chatty stage can never fill a
pipe buffer and deadlock the pipeline. On any error or interrupt every stage
is killed and reaped. Child processes get an environment without secrets.
"""
from __future__ import annotations

import logging
import re
import resource
import subprocess
import tempfile
import threading
import time
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Sequence

import psutil

from dbrecovery.util.safety import fsync_tree, scrubbed_env

log = logging.getLogger(__name__)
SAMPLE_INTERVAL = 0.05
STDERR_TAIL_CHARS = 2000
PS_TIME_RE = re.compile(r"^(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)$")


class ToolError(RuntimeError):
    """Raised when an external tool exits non-zero, cannot start, or times out."""

    def __init__(self, message: str, measurement: "Measurement | None" = None):
        super().__init__(message)
        self.measurement = measurement


@dataclass(frozen=True)
class Measurement:
    seconds: float
    client_cpu_seconds: float
    client_peak_rss_mb: float | None
    server_cpu_seconds: float | None
    returncodes: tuple[int, ...]
    stderr: str

    @property
    def ok(self) -> bool:
        return all(rc == 0 for rc in self.returncodes)

    @property
    def client_cpu_pct(self) -> float:
        return round(100 * self.client_cpu_seconds / self.seconds, 2) if self.seconds else 0.0


# ------------------------------------------------------------- server CPU (ps)
def parse_ps_time(text: str) -> float:
    """Parse `ps -o time=` output such as '0:20.94', '1:02:03.45' or '2-01:00:00.00'."""
    match = PS_TIME_RE.match(text.strip())
    if not match:
        raise ValueError(f"Unrecognised ps time {text!r}")
    days, hours, minutes, seconds = match.groups()
    return int(days or 0) * 86400 + int(hours or 0) * 3600 + int(minutes) * 60 + float(seconds)


def process_cpu_seconds(pid: int) -> float | None:
    """Cumulative CPU time of any process (ps works across OS users on macOS)."""
    try:
        out = subprocess.run(
            ["/bin/ps", "-o", "time=", "-p", str(pid)],
            capture_output=True, text=True, timeout=5, check=True,
        ).stdout
        return parse_ps_time(out)
    except (subprocess.SubprocessError, ValueError, OSError) as exc:
        log.warning("Could not read CPU time of pid %s: %s", pid, exc)
        return None


def tool_version(executable: str) -> str:
    """First line of `<tool> --version`, for the experiment's environment record."""
    try:
        out = subprocess.run([executable, "--version"], capture_output=True, text=True,
                             timeout=10, check=True, env=scrubbed_env())
    except (OSError, subprocess.SubprocessError) as exc:
        return f"unavailable ({type(exc).__name__})"
    lines = (out.stdout or out.stderr).strip().splitlines()
    return lines[0] if lines else "unknown"


# ------------------------------------------------------------- client memory
class _RssSampler(threading.Thread):
    """Background thread that tracks the peak combined RSS of the pipeline's processes."""

    def __init__(self, pids: Sequence[int]):
        super().__init__(daemon=True)
        self._pids = list(pids)
        self._halt = threading.Event()   # not `_stop`: that name is used by Thread
        self.peak_rss: int | None = None

    def _sample(self) -> None:
        total, seen = 0, False
        for pid in self._pids:
            try:
                total += psutil.Process(pid).memory_info().rss
                seen = True
            except psutil.Error:
                continue
        if seen:
            self.peak_rss = max(self.peak_rss or 0, total)

    def run(self) -> None:
        self._sample()                       # immediate first sample
        while not self._halt.wait(SAMPLE_INTERVAL):
            self._sample()

    def stop(self) -> None:
        self._halt.set()
        self.join()


def _children_cpu() -> float:
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def _read_tail(fh: IO[bytes]) -> str:
    fh.seek(0)
    return fh.read().decode("utf-8", "replace")[-STDERR_TAIL_CHARS:]


def _kill_all(procs: list[subprocess.Popen]) -> None:
    for proc in procs:
        if proc.poll() is None:
            proc.kill()
    for proc in procs:
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            log.error("Process %s did not exit after kill", proc.pid)


def run_pipeline(
    commands: Sequence[Sequence[str]],
    *,
    stdin_path: Path | None = None,
    stdout_path: Path | None = None,
    durable_path: Path | None = None,
    server_pid: int | None = None,
    timeout: float = 3600,
    check: bool = True,
) -> Measurement:
    """Run `cmd1 | cmd2 | ...` and measure it. Raises ToolError on failure if `check`."""
    if not commands:
        raise ValueError("No command given")
    names = " | ".join(Path(c[0]).name for c in commands)
    env = scrubbed_env()
    server_before = process_cpu_seconds(server_pid) if server_pid else None
    cpu_before = _children_cpu()
    procs: list[subprocess.Popen] = []
    with ExitStack() as stack:
        stdin_fh = stack.enter_context(open(stdin_path, "rb")) if stdin_path else None
        stdout_fh = stack.enter_context(open(stdout_path, "wb")) if stdout_path else None
        err_files = [stack.enter_context(tempfile.TemporaryFile()) for _ in commands]
        start = time.perf_counter()
        sampler: _RssSampler | None = None
        try:
            upstream: IO[bytes] | None = stdin_fh
            for i, cmd in enumerate(commands):
                last = i == len(commands) - 1
                proc = subprocess.Popen(
                    list(cmd),
                    stdin=upstream if upstream is not None else subprocess.DEVNULL,
                    stdout=(stdout_fh or subprocess.DEVNULL) if last else subprocess.PIPE,
                    stderr=err_files[i],
                    env=env,
                )
                if upstream is not None and upstream is not stdin_fh:
                    upstream.close()         # downstream owns it now; enables SIGPIPE
                upstream = proc.stdout
                procs.append(proc)
            sampler = _RssSampler([p.pid for p in procs])
            sampler.start()
            deadline = start + timeout
            for proc in procs:
                proc.wait(timeout=max(0.1, deadline - time.perf_counter()))
            if stdout_fh:
                stdout_fh.flush()
            if durable_path and all(p.returncode == 0 for p in procs):
                fsync_tree(durable_path)
        except subprocess.TimeoutExpired as exc:
            _kill_all(procs)
            raise ToolError(f"{names} timed out after {timeout}s") from exc
        except OSError as exc:
            _kill_all(procs)
            raise ToolError(f"{names} could not start: {exc}") from exc
        except BaseException:
            _kill_all(procs)              # Ctrl-C etc.: never leave a half-run restore behind
            raise
        finally:
            if sampler:
                sampler.stop()
        elapsed = time.perf_counter() - start
        stderr = "\n".join(t for t in (_read_tail(f) for f in err_files) if t.strip())
    cpu_after = _children_cpu()
    server_after = process_cpu_seconds(server_pid) if server_pid else None

    measurement = Measurement(
        seconds=round(elapsed, 4),
        client_cpu_seconds=round(cpu_after - cpu_before, 4),
        client_peak_rss_mb=None if sampler.peak_rss is None else round(sampler.peak_rss / 1_048_576, 2),
        server_cpu_seconds=(
            round(server_after - server_before, 2)
            if server_before is not None and server_after is not None else None
        ),
        returncodes=tuple(p.returncode for p in procs),
        stderr=stderr[-STDERR_TAIL_CHARS:],
    )
    if check and not measurement.ok:
        raise ToolError(f"{names} failed (exit codes {measurement.returncodes}): "
                        f"{measurement.stderr.strip()}", measurement)
    return measurement


def path_size_bytes(path: Path) -> int:
    """Size of a backup file, or the total of every file in a backup directory."""
    path = Path(path)
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def combine(*measurements: Measurement) -> Measurement:
    """Sequential steps as one operation (e.g. PITR = base restore + log replay)."""
    if not measurements:
        raise ValueError("Nothing to combine")
    rss = [m.client_peak_rss_mb for m in measurements if m.client_peak_rss_mb is not None]
    server = [m.server_cpu_seconds for m in measurements]
    server_total = None if any(s is None for s in server) else round(sum(s for s in server if s is not None), 2)
    return Measurement(
        seconds=round(sum(m.seconds for m in measurements), 4),
        client_cpu_seconds=round(sum(m.client_cpu_seconds for m in measurements), 4),
        client_peak_rss_mb=max(rss) if rss else None,
        server_cpu_seconds=server_total,
        returncodes=tuple(rc for m in measurements for rc in m.returncodes),
        stderr="\n".join(m.stderr for m in measurements if m.stderr)[-STDERR_TAIL_CHARS:],
    )
