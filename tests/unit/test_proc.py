import os
import sys

import pytest

from dbrecovery.util.proc import (
    Measurement,
    ToolError,
    combine,
    parse_ps_time,
    path_size_bytes,
    process_cpu_seconds,
    run_pipeline,
)

PY = sys.executable


def test_pipeline_writes_output(tmp_path):
    out = tmp_path / "out.txt"
    m = run_pipeline([[PY, "-c", "print('hello')"],
                      [PY, "-c", "import sys; sys.stdout.write(sys.stdin.read().upper())"]],
                     stdout_path=out, durable_path=out)
    assert out.read_text().strip() == "HELLO"
    assert m.ok and m.seconds > 0 and len(m.returncodes) == 2


def test_pipeline_reads_stdin(tmp_path):
    src, out = tmp_path / "in.txt", tmp_path / "out.txt"
    src.write_text("abc")
    run_pipeline([[PY, "-c", "import sys; sys.stdout.write(sys.stdin.read()[::-1])"]],
                 stdin_path=src, stdout_path=out)
    assert out.read_text() == "cba"


def test_client_cpu_is_measured_even_for_short_runs():
    m = run_pipeline([[PY, "-c", "sum(range(3_000_000))"]])
    assert m.client_cpu_seconds > 0
    assert m.client_cpu_pct > 0


def test_busy_process_has_rss():
    m = run_pipeline([[PY, "-c", "x = bytearray(30_000_000); import time; time.sleep(0.3)"]])
    assert m.client_peak_rss_mb is not None and m.client_peak_rss_mb > 20


def test_stderr_flood_does_not_deadlock(tmp_path):
    flood = "import sys; sys.stderr.write('e' * 2_000_000); print('done')"
    m = run_pipeline([[PY, "-c", "print('x')"], [PY, "-c", flood]], timeout=20)
    assert m.ok and len(m.stderr) <= 2000


def test_failure_raises_with_stderr():
    with pytest.raises(ToolError, match="boom") as info:
        run_pipeline([[PY, "-c", "import sys; sys.stderr.write('boom'); sys.exit(3)"]])
    assert info.value.measurement.returncodes == (3,)


def test_failure_without_check_returns_measurement():
    m = run_pipeline([[PY, "-c", "import sys; sys.exit(2)"]], check=False)
    assert not m.ok and m.returncodes == (2,)


def test_timeout_kills_every_stage():
    with pytest.raises(ToolError, match="timed out"):
        run_pipeline([[PY, "-c", "import time; time.sleep(30)"], [PY, "-c", "import time; time.sleep(30)"]],
                     timeout=0.5)


def test_missing_binary_kills_earlier_stages():
    with pytest.raises(ToolError, match="could not start"):
        run_pipeline([[PY, "-c", "import time; time.sleep(30)"], ["/nonexistent/tool"]], timeout=20)


def test_children_do_not_see_secrets(monkeypatch, tmp_path):
    monkeypatch.setenv("SOME_PASSWORD", "hunter2")
    monkeypatch.setenv("HARMLESS", "yes")
    out = tmp_path / "env.txt"
    run_pipeline([[PY, "-c", "import os; print(os.environ.get('SOME_PASSWORD'), os.environ.get('HARMLESS'))"]],
                 stdout_path=out)
    assert out.read_text().strip() == "None yes"


def test_server_cpu_measured_for_given_pid():
    m = run_pipeline([[PY, "-c", "pass"]], server_pid=os.getpid())
    assert m.server_cpu_seconds is not None and m.server_cpu_seconds >= 0


def test_parse_ps_time():
    assert parse_ps_time("0:20.94") == pytest.approx(20.94)
    assert parse_ps_time("1:02:03.45") == pytest.approx(3723.45)
    assert parse_ps_time("2-01:00:00.00") == pytest.approx(2 * 86400 + 3600)
    with pytest.raises(ValueError):
        parse_ps_time("abc")
    assert process_cpu_seconds(os.getpid()) > 0
    assert process_cpu_seconds(999_999_9) is None


def test_empty_pipeline_rejected():
    with pytest.raises(ValueError):
        run_pipeline([])


def test_path_size(tmp_path):
    (tmp_path / "a").write_bytes(b"x" * 10)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b").write_bytes(b"y" * 5)
    assert path_size_bytes(tmp_path) == 15 and path_size_bytes(tmp_path / "a") == 10


def test_combine():
    a = Measurement(1.0, 0.5, 10, 2.0, (0,), "")
    b = Measurement(3.0, 1.5, None, None, (0,), "w")
    c = combine(a, b)
    assert c.seconds == 4.0 and c.client_cpu_seconds == 2.0 and c.client_peak_rss_mb == 10
    assert c.server_cpu_seconds is None and c.returncodes == (0, 0)
    assert combine(a, a).server_cpu_seconds == 4.0
    with pytest.raises(ValueError):
        combine()
