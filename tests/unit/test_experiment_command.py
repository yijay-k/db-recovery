import argparse
import json

import pytest

from dbrecovery.cli import build_parser
from dbrecovery.experiments import environment
from dbrecovery.experiments.command import _out_dir, _plan
from dbrecovery.experiments.runner import Plan


def _args(*argv):
    return build_parser().parse_args(["experiment", "run", *argv])


def test_defaults_cover_both_engines_and_all_sizes():
    plan = _plan(_args())
    assert plan.engines == ("mysql", "mongodb")
    assert plan.sizes == ("10k", "25k", "50k", "full", "scale5x")
    assert (plan.repetitions, plan.warmup, plan.corruption) == (5, 1, True)


def test_quick_is_one_small_run():
    plan = _plan(_args("--quick", "--engines", "mongodb"))
    assert plan == Plan(engines=("mongodb",), sizes=("1k",), repetitions=1, warmup=0, corruption=True)


def test_options_are_parsed():
    plan = _plan(_args("--sizes", "10k,full", "--reps", "3", "--warmup", "0", "--no-corruption"))
    assert plan.sizes == ("10k", "full") and plan.repetitions == 3 and not plan.corruption


@pytest.mark.parametrize("argv", [["--engines", "oracle"], ["--sizes", "huge"], ["--sizes", ""]])
def test_unknown_values_are_rejected(argv, capsys):
    with pytest.raises(SystemExit):
        _args(*argv)


def test_existing_results_need_resume(tmp_path):
    (tmp_path / "raw.csv").write_text("x")
    with pytest.raises(ValueError, match="--resume"):
        _out_dir(_args("--out", str(tmp_path)))
    assert _out_dir(_args("--out", str(tmp_path), "--resume")) == tmp_path


def test_resume_needs_an_out_folder():
    with pytest.raises(ValueError):
        _out_dir(_args("--resume"))


def test_environment_record(tmp_path):
    plan = Plan(engines=("mongodb",), sizes=("10k",))
    info = environment.collect(plan, {"mongodb": {"server": {"version": "8.0.8"}}})
    assert info["machine"]["ram_gb"] > 0 and info["python"]
    assert info["plan"]["sizes"] == ("10k",) and info["settings"]["DELETE_FRACTION"] == 0.1
    path = environment.write(tmp_path / "env" / "environment.json", info)
    assert json.loads(path.read_text())["engines"]["mongodb"]["server"]["version"] == "8.0.8"


def test_csv_list_error_message():
    from dbrecovery.experiments.command import _csv_list

    with pytest.raises(argparse.ArgumentTypeError, match="choose from"):
        _csv_list("x", ("a", "b"), "thing")


def test_resume_refuses_a_different_plan(tmp_path):
    from dbrecovery.experiments.command import check_resume_plan

    plan = Plan(engines=("mongodb",), sizes=("10k",), repetitions=5, warmup=1)
    environment.write(tmp_path / "environment.json", environment.collect(plan, {}))
    check_resume_plan(tmp_path, plan)                                  # same plan: fine
    with pytest.raises(ValueError, match="different plan"):
        check_resume_plan(tmp_path, Plan(engines=("mongodb",), sizes=("10k",), repetitions=5, warmup=0))
