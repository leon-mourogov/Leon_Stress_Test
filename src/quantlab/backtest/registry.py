"""registry.py — construire des stratégies depuis une config, lancer des lots, ne rien recalculer."""

import hashlib
import json
import logging
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from quantlab.backtest.engine import run_backtest
from quantlab.backtest.metrics import performance
from quantlab.backtest.strategy import BuyAndHold, Momentum, SMACross, VolTarget

log = logging.getLogger(__name__)

REGISTRY = {"buy_hold": BuyAndHold, "sma": SMACross, "momentum": Momentum}


def build_strategy(spec):
    """{"type": "sma", "params": {...}, "vol_target": {...}?} -> Strategy."""
    if spec["type"] not in REGISTRY:
        raise KeyError(f"Stratégie inconnue {spec['type']!r}. Connues : {sorted(REGISTRY)}")
    strat = REGISTRY[spec["type"]](**spec.get("params", {}))
    if "vol_target" in spec:
        strat = VolTarget(strat, **spec["vol_target"])
    return strat


def data_fingerprint(prices):
    """Empreinte des données : si un seul prix change, l'empreinte change."""
    raw = pd.util.hash_pandas_object(prices, index=True).values.tobytes()
    return hashlib.sha256(raw).hexdigest()[:12]


def run_id(strategy, data_fp, cost_bps):
    """Identifiant d'un essai : stratégie COMPLÈTE (paramètres par défaut inclus), données, coûts."""
    canonical = json.dumps(
        {"strategy": strategy.name, "data": data_fp, "cost_bps": float(cost_bps)}, sort_keys=True
    )
    return hashlib.sha256(canonical.encode()).hexdigest()[:12]


def run_batch(prices, specs, cost_bps=5.0, results_dir="results"):
    out = Path(results_dir)
    out.mkdir(parents=True, exist_ok=True)
    log_path = out / "log.jsonl"
    data_fp = data_fingerprint(prices)
    rows, n_cached = [], 0
    for spec in specs:
        strat = build_strategy(spec)
        rid = run_id(strat, data_fp, cost_bps)
        path = out / f"{rid}.json"
        if path.exists():
            record = json.loads(path.read_text(encoding="utf-8"))
            n_cached += 1
        else:
            bt = run_backtest(prices, strat.signal(prices), cost_bps)
            record = {
                "run_id": rid,
                "name": strat.name,
                "spec": spec,
                "data": data_fp,
                "cost_bps": cost_bps,
                "metrics": performance(bt),
                "created": datetime.now(UTC).isoformat(timespec="seconds"),
            }
            path.write_text(json.dumps(record, indent=2), encoding="utf-8")
            with log_path.open("a", encoding="utf-8") as f:  # journal de TOUS les essais
                f.write(
                    json.dumps({"run_id": rid, "name": strat.name, "sharpe": record["metrics"]["sharpe"]})
                    + "\n"
                )
        rows.append({"run_id": rid, "name": record["name"], **record["metrics"]})
    log.info("%d essais, %d déjà en cache, %d calculés", len(specs), n_cached, len(specs) - n_cached)
    return pd.DataFrame(rows).set_index("run_id")


def main(argv=None):
    """python -m quantlab.backtest.registry : lance les essais de config/experiments.json."""
    import argparse

    from quantlab.config import load_settings
    from quantlab.market.importer import load_price_files

    p = argparse.ArgumentParser(
        prog="python -m quantlab.backtest.registry",
        description="Lot de backtests décrit en JSON ; les essais déjà faits ne sont pas refaits.",
    )
    p.add_argument("--config", default="config/settings_demo.yaml", help="configuration (fichiers de prix)")
    p.add_argument("--experiments", default="config/experiments.json", help="liste des essais (JSON)")
    p.add_argument("--series", default="SPX", help="série de prix backtestée (défaut : SPX)")
    p.add_argument("--cost", type=float, default=5.0, help="coût par transaction en bp (défaut : 5)")
    p.add_argument("--results", default="results", help="dossier des résultats (défaut : results)")
    args = p.parse_args(argv)
    prices, _ = load_price_files(load_settings(args.config).paths.prices)
    if args.series not in prices.columns:
        p.error(f"série {args.series!r} absente des fichiers de prix : {list(prices.columns)}")
    specs = json.loads(Path(args.experiments).read_text(encoding="utf-8"))
    table = run_batch(prices[args.series].dropna(), specs, args.cost, args.results)
    cols = ["name", "rendement_annuel", "vol_annuelle", "sharpe", "max_drawdown"]
    ranked = table[cols].sort_values("sharpe", ascending=False)
    print(ranked.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
