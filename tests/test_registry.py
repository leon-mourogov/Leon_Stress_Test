"""Lots de backtests : config/experiments.json se lance, et un essai déjà fait n'est pas refait."""

import json

from conftest import ROOT

from quantlab.backtest import registry


def test_experiments_file_runs_and_is_cached(tmp_path, capsys):
    args = ["--experiments", str(ROOT / "config" / "experiments.json"), "--results", str(tmp_path)]
    args += ["--config", str(ROOT / "config" / "settings_demo.yaml")]
    assert registry.main(args) == 0
    n_specs = len(json.loads((ROOT / "config" / "experiments.json").read_text(encoding="utf-8")))
    assert len(list(tmp_path.glob("*.json"))) == n_specs
    assert "SMACross" in capsys.readouterr().out
    log_lines = (tmp_path / "log.jsonl").read_text(encoding="utf-8").splitlines()
    assert registry.main(args) == 0  # deuxième passage : tout vient du cache
    assert (tmp_path / "log.jsonl").read_text(encoding="utf-8").splitlines() == log_lines
