import pytest

from dbrecovery.analysis import report, summary
from dbrecovery.experiments.results import COLUMNS, ResultWriter

SIZES = {"10k": (10_000, 50_000), "full": (99_000, 500_000)}


def _row(engine, size, rep, scenario, technique, corruption="", warmup=False, error="", **values):
    orders, total = SIZES[size]
    row = dict.fromkeys(COLUMNS, "")
    row.update(engine=engine, size=size, orders=orders, total_rows=total, rep=rep, warmup=warmup,
               scenario=scenario, technique=technique, corruption=corruption, error=error)
    row.update(values)
    return row


def _ok(**extra):
    base = dict(restore_ok=True, integrity_ok=True, completeness_pct=100.0, records_lost=0,
                records_stale=0, records_extra=0, expected_rows=100, recovered_rows=100,
                backup_client_cpu_s=0.5, backup_server_cpu_s=0.2, backup_peak_rss_mb=30,
                restore_client_cpu_s=0.4, restore_server_cpu_s=1.0, restore_peak_rss_mb=40)
    return {**base, **extra}


def _rows():
    rows = []
    for engine, slow in (("mysql", 2.0), ("mongodb", 1.0)):
        for size, scale in (("10k", 1), ("full", 10)):
            for rep in (0, 1, 2):
                warm = rep == 0
                t = slow * scale + rep          # reps 1, 2 -> mean = slow*scale + 1.5
                rows += [
                    _row(engine, size, rep, "S1", "T1", warmup=warm, **_ok(
                        backup_seconds=t, backup_bytes=1000 * scale, restore_seconds=2 * t)),
                    _row(engine, size, rep, "S1", "T2", warmup=warm, **_ok(
                        backup_seconds=t + 1, backup_bytes=250 * scale, restore_seconds=2 * t + 1)),
                    _row(engine, size, rep, "S2", "T4", warmup=warm, **_ok(
                        backup_seconds=0.1, backup_bytes=50, restore_seconds=0.2)),
                    _row(engine, size, rep, "S3", "T1", warmup=warm, **_ok(
                        backup_seconds=t, backup_bytes=1000 * scale, restore_seconds=2 * t,
                        records_lost=650, records_stale=100, integrity_ok=False, completeness_pct=97.0)),
                    _row(engine, size, rep, "S3", "T3", warmup=warm, **_ok(
                        backup_seconds=t, backup_bytes=1000 * scale, restore_seconds=2 * t + 3,
                        replay_seconds=3, log_backup_seconds=0.3, log_backup_bytes=4096)),
                ]
        for technique in ("T1", "T2"):
            for mode, ok in (("truncate", False), ("bitflip", True)):
                rows.append(_row(engine, "10k", 1, "S4", technique, corruption=mode, **_ok(
                    backup_seconds=1, backup_bytes=10, restore_seconds=1, restore_ok=ok,
                    corruption_detected=True, integrity_ok=False, completeness_pct=50.0)))
    rows.append(_row("mysql", "10k", 1, "S1", "T1", error="ToolError: boom", backup_seconds=999))
    return rows


@pytest.fixture
def run_dir(tmp_path):
    ResultWriter(tmp_path / "raw.csv").write(_rows())
    return tmp_path


@pytest.fixture
def df(run_dir):
    return summary.measured(summary.load_results(run_dir / "raw.csv"))


def test_warmup_and_error_rows_are_dropped(df):
    assert not df["warmup"].any() and (df["error"] == "").all()
    assert (df["backup_seconds"] < 999).all()


def test_dataset_table(df):
    t = summary.dataset_table(df)
    assert list(t["size"]) == ["10k", "full"] and list(t["orders"]) == [10_000, 99_000]


def test_backup_table_mean_sd_and_compression(df):
    t = summary.backup_table(df).set_index(["engine", "size", "technique"])
    row = t.loc[("mysql", "full", "T1")]
    assert row["backup_s_mean"] == pytest.approx(21.5)
    assert row["n"] == 4                                      # S1-T1 and S3-T1 rows, reps 1-2
    assert row["backup_s_sd"] == pytest.approx(0.5774, abs=1e-3)   # sample SD of 21, 22, 21, 22
    assert t.loc[("mysql", "full", "T2")]["compression_ratio"] == pytest.approx(4.0)
    assert "T3" not in t.index.get_level_values("technique")


def test_recovery_table(df):
    t = summary.recovery_table(df).set_index(["engine", "size", "case"])
    full, pitr = t.loc[("mongodb", "10k", "S3-T1")], t.loc[("mongodb", "10k", "S3-T3")]
    assert full["records_lost_mean"] == 650 and full["integrity"] == "0/2"
    assert pitr["records_lost_mean"] == 0 and pitr["integrity"] == "2/2"
    assert pitr["replay_s_mean"] == pytest.approx(3.0)
    assert "S4-T1" not in t.index.get_level_values("case")


def test_pitr_table_puts_full_restore_and_pitr_side_by_side(df):
    t = summary.pitr_table(df).set_index(["engine", "size"])
    row = t.loc[("mysql", "10k")]
    assert row["full_restore_records_lost"] == 650 and row["pitr_records_lost"] == 0
    assert row["full_restore_stale"] == 100 and row["log_backup_bytes"] == 4096


def test_corruption_table(df):
    t = summary.corruption_table(df)
    assert len(t) == 8 and t["detected"].all()
    trunc = t[(t["engine"] == "mysql") & (t["technique"] == "T1") & (t["corruption"] == "truncate")].iloc[0]
    assert not trunc["restore_ok"] and trunc["completeness_pct"] == 50.0


def test_resource_table(df):
    t = summary.resource_table(df).set_index(["engine", "size", "step"])
    row = t.loc[("mysql", "10k", "T1 backup")]
    assert row["client_cpu_s"] == pytest.approx(0.5) and row["server_cpu_s"] == pytest.approx(0.2)


def test_privilege_table_matches_the_account_setup():
    t = report.privilege_table()
    mysql_backup = t[(t["engine"] == "MySQL") & t["step"].str.startswith("Backup")].iloc[0]
    assert "REPLICATION CLIENT" in mysql_backup["privileges"]
    mongo_pitr = t[(t["engine"] == "MongoDB") & (t["step"] == "Point-in-time replay")].iloc[0]
    assert "anyAction" in mongo_pitr["privileges"]


def test_build_writes_tables_charts_and_results_page(run_dir):
    out = report.build(run_dir)
    page = (run_dir / "RESULTS.md").read_text()
    assert out == run_dir / "RESULTS.md"
    for name in ("Backup", "Recovery", "Point-in-time", "Corrupted", "Privileges"):
        assert name in page
    assert "± " in page and "charts/" in page
    pngs = sorted(p.name for p in (run_dir / "charts").glob("*.png"))
    assert len(pngs) >= 5 and all((run_dir / "charts" / p).stat().st_size > 5_000 for p in pngs)
    csvs = {p.name for p in (run_dir / "tables").glob("*.csv")}
    assert {"backup.csv", "recovery.csv", "pitr.csv", "corruption.csv", "resources.csv"} <= csvs


def test_build_copes_with_a_partial_run(tmp_path):
    rows = [r for r in _rows() if r["engine"] == "mongodb" and r["scenario"] in ("S1",)]
    ResultWriter(tmp_path / "raw.csv").write(rows)
    report.build(tmp_path)
    assert "No rows" in (tmp_path / "RESULTS.md").read_text()      # empty sections say so


def test_readme_section_is_replaced_between_markers(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text(f"intro\n{report.START}\nold\n{report.END}\noutro\n")
    report.update_readme(readme, "new results")
    report.update_readme(readme, "newer results")
    text = readme.read_text()
    assert "newer results" in text and "old" not in text and "new results\n" not in text
    assert text.startswith("intro") and text.rstrip().endswith("outro")


def test_readme_without_markers_is_refused(tmp_path):
    readme = tmp_path / "README.md"
    readme.write_text("no markers")
    with pytest.raises(ValueError):
        report.update_readme(readme, "x")
