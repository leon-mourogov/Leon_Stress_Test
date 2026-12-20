"""Scénarios de stress : chocs de spot, de vol et de courbe."""

import json

import pytest

from quantlab.errors import ConfigError
from quantlab.risk.library import load_limits, load_scenarios
from quantlab.risk.scenario import BASE, Scenario


def test_base_scenario_changes_nothing(md):
    assert BASE.apply(md) == md


def test_scenario_is_immutable():
    sc = Scenario("x", spot_shocks={"SX5E": -0.1})
    with pytest.raises(TypeError):
        sc.spot_shocks["SX5E"] = -0.5


def test_unknown_factor_is_rejected(md):
    with pytest.raises(KeyError, match="NKY"):
        Scenario("x", spot_shocks={"NKY": -0.1}).apply(md)


def test_vol_floor(md):
    shocked = Scenario("x", vol_shocks={"SX5E": -0.50}).apply(md)
    assert shocked.vols["SX5E"] == pytest.approx(0.01)


def test_json_curve_keys_are_converted(tmp_path, md):
    path = tmp_path / "sc.json"  # tmp_path : dossier temporaire propre à ce test
    path.write_text(json.dumps([{"name": "Pente", "curve_shocks": {"EUR": {"0.25": 0, "2": 25, "10": 100}}}]))
    rates = load_scenarios(path)[0].apply(md).curves["EUR"].rates
    assert rates[-1] == pytest.approx(0.03)  # 10 ans : +100 bp (et pas +25 bp)


@pytest.mark.parametrize(
    "content, message",
    [
        ('[{"name": "x"', "JSON invalide"),
        ('[{"spot_shocks": {}}]', "scénario n°1"),
        ('[{"name": "x"}, {"name": "x"}]', "en double"),
        ('{"name": "x"}', "liste de scénarios"),
    ],
)
def test_invalid_scenario_file_is_a_config_error(tmp_path, content, message):
    path = tmp_path / "sc.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load_scenarios(path)


@pytest.mark.parametrize(
    "content, message",
    [('{"var99": ', "JSON invalide"), ('{"var99": -5}', "non positives"), ("[1, 2]", "objet")],
)
def test_invalid_limits_file_is_a_config_error(tmp_path, content, message):
    path = tmp_path / "limits.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load_limits(path)


def test_missing_scenario_and_limits_files(tmp_path):
    with pytest.raises(ConfigError, match="introuvable"):
        load_scenarios(tmp_path / "absent.json")
    with pytest.raises(ConfigError, match="introuvable"):
        load_limits(tmp_path / "absent.json")
