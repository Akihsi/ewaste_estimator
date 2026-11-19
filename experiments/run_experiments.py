"""Generate every table/figure for the paper from the sourced data (no database needed).

    python experiments/run_experiments.py
Writes CSV + PNG files to ./results. Cost inputs (INR/kg) are the app defaults - change COSTS to match yours.
"""
import csv, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from recovery import engine
from recovery.data_loader import build_catalog, composition_tuples, weibull_cdf, weibull_median, DATA

OUT = ROOT / "results"; OUT.mkdir(exist_ok=True)
COSTS = dict(processing_cost_per_kg=25.0, logistics_cost_per_kg=10.0)   # app defaults (assumptions)
EFF, AGE, COND = 0.80, 5, "non_working"
cat = build_catalog()
VOL = {m["name"]: m["volatility"] for m in cat["materials"].values()}
plt.rcParams.update({"font.family": "serif", "font.size": 9})
SHADE = {"HIGH VIABILITY": "#4D4D4D", "MARGINAL": "#999999", "LOW VIABILITY": "#D0D0D0"}


def run(key, qty, eff=EFF, cond=COND, age=AGE, comp=None, **kw):
    d = cat["devices"][key]
    comp = comp or composition_tuples(cat, key)
    return engine.estimate(comp, d["weight_kg"], qty, cond, age, eff, COSTS["processing_cost_per_kg"],
                           COSTS["logistics_cost_per_kg"], with_simulator=False)


def write(name, header, rows):
    with open(OUT / name, "w", newline="") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)


LAP = "0303"
# E1 worked example: 10 non-working laptops/tablets ---------------------------------------
e = run(LAP, 10)
write("e1_worked_example.csv", ["item", "value"], [
    ["device", cat["devices"][LAP]["name"]], ["units", 10], ["weight_kg", e.total_weight_kg],
    ["gross_value_inr", e.gross_value], ["processing_cost_inr", e.processing_cost], ["logistics_cost_inr", e.logistics_cost],
    ["net_value_inr", e.net_value], ["net_margin_pct", e.margin_pct], ["viability", e.viability],
    ["break_even_efficiency", e.break_even_efficiency]])
rows = e.materials.sort_values("gross_value", ascending=False)
write("e1_material_breakdown.csv", ["material", "quantity_kg", "recovery_rate", "recoverable_kg", "price_inr_per_kg", "gross_inr", "share_pct"],
      [[r.material, round(r.quantity_kg, 5), round(r.recovery_rate, 3), round(r.recoverable_kg, 5), r.price_per_kg,
        round(r.gross_value, 2), round(100 * r.gross_value / e.gross_value, 1)] for r in rows.itertuples()])

# E2 recovery-efficiency sensitivity ---------------------------------------------------------
rates = [0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 0.95]
res = [run(LAP, 10, r) for r in rates]
write("e2_efficiency_sensitivity.csv", ["efficiency", "gross_inr", "net_inr", "margin_pct", "viability"],
      [[f"{r:.0%}", round(x.gross_value), round(x.net_value), x.margin_pct, x.viability] for r, x in zip(rates, res)])
fig, ax = plt.subplots(figsize=(3.4, 2.3), dpi=300)
ax.bar([f"{r:.0%}" for r in rates], [x.net_value for x in res], color=[SHADE[x.viability] for x in res], edgecolor="black", lw=.6)
ax.axhline(0, color="black", lw=.6); ax.set_xlabel("Recovery efficiency"); ax.set_ylabel("Net recovery value (INR)")
plt.xticks(rotation=60, fontsize=7)
for s in ("top", "right"): ax.spines[s].set_visible(False)
plt.tight_layout(); plt.savefig(OUT / "fig_efficiency_sensitivity.png"); plt.close()

# E3 price sensitivity ------------------------------------------------------------------------
def scaled(key, only=None, m=1.0):
    return [(n, g, p * (m if only is None or n == only else 1.0), rf) for n, g, p, rf in composition_tuples(cat, key)]
mult = [0.6, 0.8, 1.0, 1.2, 1.4]
rows3 = [[f"{m-1:+.0%}"] + [round(run(LAP, 10, comp=scaled(LAP, o, m)).net_value) for o in ("Gold", "Copper", None)] for m in mult]
write("e3_price_sensitivity.csv", ["price_change", "net_gold_only", "net_copper_only", "net_all_materials"], rows3)
fig, ax = plt.subplots(figsize=(3.4, 2.3), dpi=300)
for col, lab, ls in [(1, "Gold only", "-"), (2, "Copper only", "--"), (3, "All materials", ":")]:
    ax.plot([m - 1 for m in mult], [r[col] for r in rows3], ls, color="black", marker="o", ms=3, label=lab)
ax.set_xlabel("Price change"); ax.set_ylabel("Net recovery value (INR)"); ax.legend(frameon=False, fontsize=7)
ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
for s in ("top", "right"): ax.spines[s].set_visible(False)
plt.tight_layout(); plt.savefig(OUT / "fig_price_sensitivity.png"); plt.close()

# E4 device comparison (100 units each) ------------------------------------------------------
rows4 = []
for k, d in cat["devices"].items():
    x = run(k, 100); top = x.materials.sort_values("gross_value", ascending=False).iloc[0]
    rows4.append([d["name"], d["unu_key"], d["eu6"], x.total_weight_kg, round(x.gross_value), round(x.processing_cost + x.logistics_cost),
                  round(x.net_value), x.margin_pct, x.viability, f"{100*x.break_even_efficiency:.1f}" if x.break_even_efficiency else "",
                  top.material, round(100 * top.gross_value / x.gross_value, 1)])
write("e4_device_comparison.csv", ["device", "unu_key", "eu6_category", "batch_kg", "gross_inr", "cost_inr", "net_inr", "margin_pct",
                                   "viability", "break_even_pct", "top_material", "top_material_share_pct"], rows4)

# E5 condition effect and lifetime ----------------------------------------------------------
write("e5_condition_effect.csv", ["condition", "gross_inr", "net_inr", "margin_pct", "viability"],
      [[c, round(run(LAP, 100, cond=c).gross_value), round(run(LAP, 100, cond=c).net_value), run(LAP, 100, cond=c).margin_pct,
        run(LAP, 100, cond=c).viability] for c in engine.CONDITIONS])
d = cat["devices"][LAP]
write("e5_lifetime_laptop.csv", ["age_years", "share_discarded_pct"],
      [[a, round(100 * weibull_cdf(a, d["alpha"], d["beta"]), 1)] for a in (2, 4, 6, 8, 10, 12)] +
      [["median_lifetime_years", round(weibull_median(d["alpha"], d["beta"]), 1)]])

# E6 Monte Carlo -------------------------------------------------------------------------------
mc = engine.monte_carlo(composition_tuples(cat, LAP), VOL, d["weight_kg"], 10, COND, AGE, EFF, **COSTS, runs=10000)
write("e6_monte_carlo.csv", ["metric", "value"], [["runs", 10000], ["base_net_inr", round(mc["base"], 1)], ["mean_net_inr", round(mc["mean"], 1)],
      ["sd_net_inr", round(mc["sd"], 1)], ["p5_inr", round(mc["p5"], 1)], ["p50_inr", round(mc["p50"], 1)], ["p95_inr", round(mc["p95"], 1)],
      ["prob_loss", round(mc["prob_loss"], 4)]])
fig, ax = plt.subplots(figsize=(3.4, 2.3), dpi=300)
ax.hist(mc["samples"], bins=50, color="#777777", edgecolor="white", lw=.3); ax.axvline(mc["base"], color="black", ls="--", lw=.8)
ax.set_xlabel("Net recovery value (INR)"); ax.set_ylabel("Frequency")
for s in ("top", "right"): ax.spines[s].set_visible(False)
plt.tight_layout(); plt.savefig(OUT / "fig_monte_carlo.png"); plt.close()

# E7 composition cross-check against Babbitt et al. (2020) disassembly BOM ----------------------
bom = {r["product"]: r for r in csv.DictReader(open(DATA / "babbitt2020_bom_summary.csv"))}
MAP = {"0303": "Laptop", "0306": "Smart phone", "0302": "Traditional / Integrated desktop", "0309": "LCD monitor",
       "0408": "LCD TV", "0304": "Printer", "0702": "Gaming console"}
rows7 = []
for k, b in MAP.items():
    dd = cat["devices"][k]; w = dd["weight_kg"] * 1000
    cu_un = 100 * dd["grams"].get("Cu", 0) / w; al_un = 100 * dd["grams"].get("Al", 0) / w
    r = bom[b]; f = lambda x: round(100 * float(x), 1) if x not in ("", None) else ""
    rows7.append([dd["name"], b, round(w), round(float(r["avg_mass_g"])), round(cu_un, 1), f(r["Cu"]), round(al_un, 1), f(r["Al"])])
write("e7_composition_crosscheck.csv", ["device", "babbitt_product", "un_weight_g", "babbitt_avg_mass_g", "cu_pct_un", "cu_pct_babbitt", "al_pct_un", "al_pct_babbitt"], rows7)

print("Wrote:", ", ".join(p.name for p in sorted(OUT.iterdir())))
