"""library.py — bibliothèque de scénarios : JSON (hypothétiques) et fenêtres historiques."""

import json
from pathlib import Path

import numpy as np

from quantlab.errors import ConfigError
from quantlab.risk.scenario import Scenario


def _curve_shock(value):
    """JSON : les clés de dictionnaire sont TOUJOURS des chaînes -> on les convertit en float."""
    if isinstance(value, dict):
        return {float(t): float(bp) for t, bp in value.items()}
    return float(value)


def load_scenarios(path):
    """Scénarios JSON -> liste de Scenario. Toute anomalie du fichier est une ConfigError."""
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"Fichier de scénarios introuvable : {path}")
    try:
        specs = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ConfigError(f"{path.name} : JSON invalide ligne {e.lineno} ({e.msg})") from e
    if not isinstance(specs, list):
        raise ConfigError(f"{path.name} : une liste de scénarios est attendue")
    scenarios = []
    for i, s in enumerate(specs, start=1):
        try:
            scenarios.append(
                Scenario(
                    name=s["name"],
                    spot_shocks=s.get("spot_shocks", {}),
                    vol_shocks=s.get("vol_shocks", {}),
                    curve_shocks={ccy: _curve_shock(v) for ccy, v in s.get("curve_shocks", {}).items()},
                    description=s.get("description", ""),
                )
            )
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            raise ConfigError(f"{path.name}, scénario n°{i} : {type(e).__name__} {e}") from e
    names = [s.name for s in scenarios]
    if len(names) != len(set(names)):
        raise ConfigError(f"{path.name} : noms de scénarios en double")
    return scenarios


def load_limits(path):
    """Limites JSON {métrique: limite > 0}. Toute anomalie du fichier est une ConfigError."""
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"Fichier de limites introuvable : {path}")
    try:
        limits = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ConfigError(f"{path.name} : JSON invalide ligne {e.lineno} ({e.msg})") from e
    if not isinstance(limits, dict):
        raise ConfigError(f"{path.name} : un objet {{métrique: limite}} est attendu")
    numeric = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)  # noqa: E731
    bad = {k: v for k, v in limits.items() if not numeric(v) or v <= 0}
    if bad:
        raise ConfigError(f"{path.name} : limites non numériques ou non positives {bad}")
    return {k: float(v) for k, v in limits.items()}


def worst_window(prices, horizon=20):
    """Date de fin de la pire variation sur `horizon` jours ouvrés."""
    change = prices / prices.shift(horizon) - 1
    end = change.idxmin()
    return prices.index[prices.index.get_loc(end) - horizon], end, float(change.min())


def historical_scenario(prices, start, end, mapping, name=None, vol_window=20):
    """Rejoue une fenêtre historique.

    prices  : DataFrame de prix (une colonne par série historique)
    mapping : {facteur du book: colonne historique}, ex. {"SX5E": "SPX"} (proxy)
    Spot : variation relative start -> end. Vol : variation de la vol réalisée (annualisée)
    entre la fenêtre qui précède `start` et la fenêtre qui finit à `end`.
    """
    rets = np.log(prices).diff()
    spots, vols = {}, {}
    for factor, col in mapping.items():
        spots[factor] = float(prices.loc[end, col] / prices.loc[start, col] - 1)
        before = rets[col].loc[:start].iloc[-vol_window:].std() * np.sqrt(252)
        during = rets[col].loc[:end].iloc[-vol_window:].std() * np.sqrt(252)
        vols[factor] = float(during - before)
    label = name or f"Historique {start:%Y-%m-%d} -> {end:%Y-%m-%d}"
    return Scenario(
        label,
        spot_shocks=spots,
        vol_shocks=vols,
        description=f"Fenêtre {start:%Y-%m-%d} / {end:%Y-%m-%d}, mapping {mapping}",
    )
