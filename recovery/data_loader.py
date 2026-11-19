"""Build the device/material catalogue from the sourced data files in recovery/data/.

Sources
  * UN E-waste Statistics Guidelines, 3rd ed. (UNITAR/UNU, 2026; CC BY 4.0, doi:10.5281/zenodo.18328494)
      - Annex 7: material composition, mg element per kg waste, by EU-6PV category (2024)
      - Annex 6: average per-unit weights by UNU-KEY (kg)
      - Annex 5a: Weibull lifetime parameters (EU-27)
      - Table 27: smartphone grades (composition_overrides.csv)
  * Babbitt et al. (2020), Sci. Data 7:251 - disassembly-based bill of materials (cross-check only)
  * prices.csv - metal prices in INR/kg with date and source (update before use!)
Grams of material per unit = (mg/kg category composition) x (kg per unit) / 1000.
"""
import csv
import math
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
CATEGORY_COLUMN = {  # EU-6PV category name (unu_keys_v2.csv) -> Annex 7 column
    "Temperature exchange equipment": "WEEE_Cat1", "Screens and monitors": "WEEE_Cat2", "Lamps": "WEEE_Cat3",
    "Large equipment (excl. photovoltaic panels)": "WEEE_Cat4a", "Photovoltaic panels (incl. inverters)": "WEEE_Cat4b",
    "Small equipment": "WEEE_Cat5", "Small IT": "WEEE_Cat6"}


def _rows(name):
    with open(DATA / name, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def load_prices():
    """symbol -> dict(name, price (INR/kg) or None, date, source, volatility)."""
    out = {}
    for r in _rows("prices.csv"):
        out[r["symbol"]] = dict(name=r["name"], price=_num(r["price_inr_per_kg"]), date=r["price_date"],
                                source=r["price_source"], volatility=_num(r["volatility"]) or 0.2)
    return out


def load_weights(year="2024"):
    """unu_key -> kg per unit (latest non-empty year)."""
    out = {}
    for r in _rows("unu_annex6_weights_kg.csv"):
        years = [y for y in ("2024", "2023", "2022", "2021", "2020", "2015", "2010") if _num(r.get(y)) is not None]
        if years:
            out[r["UNU-KEY"].strip()] = _num(r[year] if _num(r.get(year)) is not None else r[years[0]])
    return out


def load_lifetimes():
    """unu_key -> (alpha, beta) EU-27 Weibull parameters (None for 0002)."""
    out = {}
    for r in _rows("unu_annex5a_lifetimes.csv"):
        a, b = _num(r["EU-27 Alpha"]), _num(r["EU-27 Beta"])
        out[r["UNU-KEY"].strip()] = (a, b) if a and b else (None, None)
    return out


def load_composition_mg_per_kg():
    """EU-6PV Annex 7 column -> {symbol: mg element per kg}."""
    out = {c: {} for c in CATEGORY_COLUMN.values()}
    for r in _rows("unu_annex7_composition_mg_per_kg.csv"):
        sym = r["Material"].strip()
        if sym.startswith("Other"):
            continue
        for col in out:
            v = _num(r.get(col))
            if v is not None:
                out[col][sym] = v
    return out


def load_unu_keys():
    return {r["UNU-KEY"].strip(): r for r in _rows("unu_keys_v2.csv")}


def load_overrides():
    out = {}
    for r in _rows("composition_overrides.csv"):
        out.setdefault(r["unu_key"].strip(), {})[r["symbol"]] = (float(r["mg_per_kg"]), r["source"])
    return out


def build_catalog():
    """Returns dict(materials=..., devices=..., unpriced=[symbols present in data without a price])."""
    prices, weights, life = load_prices(), load_weights(), load_lifetimes()
    comp, keys, over = load_composition_mg_per_kg(), load_unu_keys(), load_overrides()
    devices, used, unpriced = {}, set(), set()
    for r in _rows("devices.csv"):
        key = r["unu_key"].strip()
        cat = keys[key]["EU-6PV"].strip()
        mgkg = dict(comp[CATEGORY_COLUMN[cat]])
        source = f"UN Guidelines Annex 7 ({cat})"
        if key in over:
            for sym, (v, src) in over[key].items():
                mgkg[sym] = v
            source += "; metals overridden by Table 27"
        w = weights[key]
        grams = {}
        for sym, mg in mgkg.items():
            p = prices.get(sym)
            if p is None or p["price"] is None:
                unpriced.add(sym)
                continue
            grams[sym] = mg * w / 1000.0
            used.add(sym)
        alpha, beta = life.get(key, (None, None))
        devices[key] = dict(name=r["display_name"], unu_key=key, eu6=cat, weight_kg=w, grams=grams,
                            alpha=alpha, beta=beta, source=source,
                            unu_description=keys[key]["UNU-KEY Description"])
    materials = {s: prices[s] for s in sorted(used)}
    return dict(materials=materials, devices=devices, unpriced=sorted(unpriced))


def composition_tuples(catalog, key, recovery_factor=1.0):
    """(name, grams_per_unit, price_per_kg, recovery_factor) tuples used by the engine."""
    d, m = catalog["devices"][key], catalog["materials"]
    return [(m[s]["name"], g, m[s]["price"], recovery_factor) for s, g in d["grams"].items()]


def weibull_cdf(age, alpha, beta):
    return 1.0 - math.exp(-((max(age, 0.0) / beta) ** alpha))


def weibull_median(alpha, beta):
    return beta * (math.log(2.0) ** (1.0 / alpha))
