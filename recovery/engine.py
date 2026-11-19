"""Calculation & Recovery Engine.

Formulas (from the project design):
    Recoverable Quantity = Material Quantity x Recovery Rate
    Gross Recovery Value = Recoverable Quantity x Material Price
    Net Recovery Value   = Gross Value - Processing Cost - Logistics Cost
"""
from dataclasses import dataclass, field
from decimal import Decimal

import numpy as np
import pandas as pd

CONDITIONS = {
    # condition -> multiplier on recovery rate (damaged devices lose material)
    "working": 1.00,
    "non_working": 0.95,
    "damaged": 0.85,
}
CONDITION_LABELS = {"working": "Working", "non_working": "Non-working", "damaged": "Damaged / broken"}

HIGH_MARGIN = 0.50      # net / gross >= 50%  -> HIGH VIABILITY
MARGINAL_MARGIN = 0.20  # net / gross >= 20%  -> MARGINAL, else LOW VIABILITY
SIMULATOR_RATES = (0.60, 0.80, 0.95)


AGE_LOSS_PER_YEAR = 0.0   # The old -2%/yr rule had no data behind it; age is now reported through the
                          # Weibull end-of-life share (data_loader.weibull_cdf). Set e.g. 0.02 to restore it.


def age_factor(age_years: int) -> float:
    """Optional recovery penalty for age (disabled by default, see AGE_LOSS_PER_YEAR)."""
    return float(max(0.70, 1.0 - AGE_LOSS_PER_YEAR * age_years))


def classify(gross: float, net: float) -> str:
    if gross <= 0 or net <= 0:
        return "LOW VIABILITY"
    margin = net / gross
    if margin >= HIGH_MARGIN:
        return "HIGH VIABILITY"
    if margin >= MARGINAL_MARGIN:
        return "MARGINAL"
    return "LOW VIABILITY"


@dataclass
class EstimateResult:
    materials: pd.DataFrame
    total_weight_kg: float
    gross_value: float
    processing_cost: float
    logistics_cost: float
    net_value: float
    viability: str
    effective_rate: float
    break_even_efficiency: float | None = None
    simulator: list = field(default_factory=list)

    @property
    def margin_pct(self) -> float:
        return round(100 * self.net_value / self.gross_value, 1) if self.gross_value > 0 else 0.0


def _f(x):
    return float(x) if isinstance(x, Decimal) else x


def estimate(composition, avg_weight_kg, quantity, condition, age_years,
             recovery_efficiency, processing_cost_per_kg, logistics_cost_per_kg,
             with_simulator=True) -> EstimateResult:
    """composition: iterable of (name, grams_per_unit, price_per_kg, recovery_factor)."""
    rows = [(n, _f(g), _f(p), _f(rf)) for n, g, p, rf in composition]
    df = pd.DataFrame(rows, columns=["material", "grams_per_unit", "price_per_kg", "recovery_factor"])

    adj = CONDITIONS[condition] * age_factor(age_years)
    eff = float(np.clip(recovery_efficiency, 0, 1))

    df["quantity_kg"] = df["grams_per_unit"] * quantity / 1000.0
    df["recovery_rate"] = np.clip(eff * adj * df["recovery_factor"], 0, 1)
    df["recoverable_kg"] = df["quantity_kg"] * df["recovery_rate"]
    df["gross_value"] = df["recoverable_kg"] * df["price_per_kg"]

    total_weight = _f(avg_weight_kg) * quantity
    gross = float(df["gross_value"].sum())
    processing = _f(processing_cost_per_kg) * total_weight
    logistics = _f(logistics_cost_per_kg) * total_weight
    net = gross - processing - logistics

    result = EstimateResult(
        materials=df.round(4), total_weight_kg=round(total_weight, 3),
        gross_value=round(gross, 2), processing_cost=round(processing, 2),
        logistics_cost=round(logistics, 2), net_value=round(net, 2),
        viability=classify(gross, net), effective_rate=round(eff * adj, 4),
        break_even_efficiency=break_even_efficiency(eff, gross, processing + logistics))

    if with_simulator:
        result.simulator = what_if(composition, avg_weight_kg, quantity, condition, age_years,
                                   processing_cost_per_kg, logistics_cost_per_kg)
    return result


def break_even_efficiency(efficiency, gross, total_cost):
    """Batch efficiency at which NRV = 0. Gross value is linear in efficiency (before clipping), so
    r_BE = r0 * (C_proc + C_log) / GRV0. Returns None when there is no gross value."""
    return round(float(efficiency) * total_cost / gross, 4) if gross and gross > 0 else None


def monte_carlo(composition, volatility, avg_weight_kg, quantity, condition, age_years, recovery_efficiency,
                processing_cost_per_kg, logistics_cost_per_kg, runs=5000, seed=42,
                recovery_sd=0.05, cost_halfwidth=0.20):
    """Propagate uncertainty to net value. composition: (name, grams, price, rf); volatility: {name: sigma}.
    Prices ~ lognormal(0, sigma); efficiency ~ Normal(r0, recovery_sd) clipped to [0.05, 1];
    both cost rates scaled by Uniform(1-h, 1+h)."""
    rng = np.random.default_rng(seed)
    comp = [(n, _f(g), _f(p), _f(rf)) for n, g, p, rf in composition]
    nets = np.empty(runs)
    for i in range(runs):
        c = [(n, g, p * rng.lognormal(0.0, volatility.get(n, 0.2)), rf) for n, g, p, rf in comp]
        eff = float(np.clip(rng.normal(recovery_efficiency, recovery_sd), 0.05, 1.0))
        k = rng.uniform(1 - cost_halfwidth, 1 + cost_halfwidth)
        nets[i] = estimate(c, avg_weight_kg, quantity, condition, age_years, eff,
                           _f(processing_cost_per_kg) * k, _f(logistics_cost_per_kg) * k,
                           with_simulator=False).net_value
    base = estimate(comp, avg_weight_kg, quantity, condition, age_years, recovery_efficiency,
                    processing_cost_per_kg, logistics_cost_per_kg, with_simulator=False).net_value
    return dict(base=base, mean=float(nets.mean()), sd=float(nets.std()), p5=float(np.percentile(nets, 5)),
                p50=float(np.percentile(nets, 50)), p95=float(np.percentile(nets, 95)),
                prob_loss=float((nets <= 0).mean()), samples=nets)


def what_if(composition, avg_weight_kg, quantity, condition, age_years,
            processing_cost_per_kg, logistics_cost_per_kg, rates=SIMULATOR_RATES):
    """What-If Recovery Simulator: how recovery efficiency changes net value."""
    out = []
    for r in rates:
        res = estimate(composition, avg_weight_kg, quantity, condition, age_years, r,
                       processing_cost_per_kg, logistics_cost_per_kg, with_simulator=False)
        out.append({"rate_pct": int(round(r * 100)), "gross": res.gross_value,
                    "net": res.net_value, "viability": res.viability})
    return out
