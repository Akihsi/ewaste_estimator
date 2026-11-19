# E-Waste Value and Recovery Estimator

A web-based decision support system that estimates what a batch of e-waste is worth, subtracts processing and
logistics costs, and classifies the batch as **HIGH VIABILITY**, **MARGINAL**, or **LOW VIABILITY**.

**Stack:** Django · Python · Pandas / NumPy · Bootstrap · Chart.js · SQLite (default) or MySQL

**Authors:** Anmol Bansal, Ishika Gupta, Gunthala Ramya — Dept. of Computer Science and Engineering, Manav Rachna University, Faridabad, India

---

## Features

- **Valuation model:** material content × recovery rate × price → gross value; minus processing and logistics → net value.
- **Viability verdict** from the net margin (≥ 50 % high, ≥ 20 % marginal, otherwise low; net ≤ 0 is always low).
- **Sourced data:** composition from the UN E-waste Statistics Guidelines; every price carries a date and source.
- **What-if simulator** (60 / 80 / 95 % efficiency) and a live JSON endpoint for the slider.
- **Break-even efficiency:** the efficiency at which net value is zero.
- **Monte Carlo uncertainty analysis** (price, efficiency and cost uncertainty), run from the experiment script.
- **Weibull end-of-life share** and median lifetime for the device age (EU-27 parameters).
- **History page** with summary counts and CSV export; Django admin for editing prices, compositions and factors.
- **12 devices:** laptop/tablet, smartphone, desktop PC, flat-panel monitor, flat-panel TV, printer/scanner,
  telecom equipment, game console, refrigerator, washing machine, air conditioner, microwave oven.
  (CRT TVs and monitors are excluded because a category average is not valid for products that heavy.)

---

## Requirements

- Python 3.10 or newer
- pip

`requirements.txt` installs Django ≥ 5.0, pandas, NumPy and matplotlib. `mysqlclient` is only needed for MySQL.

---

## Quick start

```bash
# 1. Go to the project folder
cd ewaste_estimator

# 2. (Recommended) create a virtual environment
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create the database and load the sourced catalogue
python manage.py migrate
python manage.py seed_data

# 5. (Optional) run the 13 automated tests
python manage.py test

# 6. Start the app
python manage.py runserver
```

Open <http://127.0.0.1:8000>. Choose a device, enter the quantity, condition, average age, recovery efficiency and
the processing and logistics cost per kg, then submit.

**Upgrading from v1:** delete the old `db.sqlite3` first (the migration was regenerated), then repeat steps 4–6.

### Regenerate the paper's tables and figures

```bash
python experiments/run_experiments.py
```

This needs no database or server. It writes CSV and PNG files to `results/` (see [Experiments](#experiments)).

### Using MySQL instead of SQLite

Install `mysqlclient`, then set environment variables before `migrate`:

```bash
export DB_ENGINE=mysql DB_NAME=ewaste DB_USER=root DB_PASSWORD=secret DB_HOST=127.0.0.1 DB_PORT=3306
```

### Admin interface (optional)

```bash
python manage.py createsuperuser
```

Then open <http://127.0.0.1:8000/admin/> to edit materials, prices, device types and compositions.

---

## Model

Implemented in `recovery/engine.py`.

| Quantity | Formula |
|---|---|
| Material held | `Q_mat = n · g / 1000` (kg), where `g` is grams per unit |
| Recovery rate | `r = min(1, η · f_condition · k_material)` |
| Recoverable | `Q_rec = Q_mat · r` |
| Gross value | `GRV = Σ Q_rec · price` |
| Net value | `NRV = GRV − processing − logistics` (cost per kg × batch weight) |
| Margin | `m = NRV / GRV` |
| Break-even efficiency | `r_BE = r0 · (C_proc + C_log) / GRV0` |
| Lifetime share | `F(a) = 1 − exp[−(a/β)^α]` |

- `η` is the batch recovery efficiency you enter. Condition factors: working 1.00, non-working 0.95, damaged 0.85.
  The per-material factor `k` is 1 by default.
- **Viability:** NRV ≤ 0 → LOW; margin ≥ 50 % → HIGH; margin ≥ 20 % → MARGINAL; otherwise LOW.
- **Age** does not change recovery. (The old −2 %/year penalty was removed because no data supported it; set
  `AGE_LOSS_PER_YEAR` in `engine.py` to restore it.)
- **Monte Carlo:** prices × log-normal(σ per material), efficiency ~ Normal(η, 0.05) clipped to [0.05, 1], both cost
  rates × Uniform(0.8, 1.2).

---

## Data (`recovery/data/`)

Grams of material per unit = (mg/kg for the device's EU-6 category) × (kg per unit) ÷ 1000.

| File | Contents | Source |
|---|---|---|
| `unu_annex7_composition_mg_per_kg.csv` | mg of each element per kg of waste, by EU-6 category | UN *E-waste Statistics Guidelines*, 3rd ed. (UNITAR/UNU, 2026), Annex 7, CC BY 4.0, doi:10.5281/zenodo.18328494 |
| `unu_annex6_weights_kg.csv` | Average kg per unit by UNU-KEY | same, Annex 6 |
| `unu_annex5a_lifetimes.csv` | Weibull lifetime parameters (EU-27) | same, Annex 5a |
| `unu_keys_v2.csv` | UNU-KEY → EU-6 category | same |
| `composition_overrides.csv` | Smartphone grades (Au 185, Ag 780, Pd 40, Pt 1 mg/kg; Cu 4.2 %) | same, Table 27 |
| `babbitt2020_bom_summary.csv` | Bulk material shares from a teardown of 95 products (**cross-check only**) | Babbitt et al., *Sci. Data* 7:251 (2020), doi:10.1038/s41597-020-0573-9 |
| `prices.csv` | Metal prices in INR/kg with date and source | Au, Ag: IBJA rate, 19 Nov 2026. Cu, Al, Ni, Sn, Zn, Pb: LME cash, 17 Nov 2026, at INR 93.63 per USD |
| `devices.csv` | Which UNU-KEYs appear in the app | Project choice |

To add a device, add its UNU-KEY and display name to `devices.csv` and re-run `seed_data` on a fresh database.
To update prices, edit `prices.csv` (or use the admin) and re-run the experiments.

---

## Web interface

| Endpoint | Method | Purpose |
|---|---|---|
| `/` | GET, POST | Input form, result report, charts |
| `/api/simulate/` | GET (JSON) | Gross, costs, net, class and break-even for given inputs |
| `/history/` | GET | Recent estimates and summary counts |
| `/history/export.csv` | GET | CSV export of the estimate log |
| `/admin/` | — | Django admin |

Example:

```
/api/simulate/?device=1&quantity=10&condition=non_working&age_years=5&recovery_efficiency=80&processing_cost_per_kg=25&logistics_cost_per_kg=10
```

Invalid input returns HTTP 400.

---

## Experiments

`python experiments/run_experiments.py` writes to `results/`:

| ID | Experiment | Output |
|---|---|---|
| E1 | Worked example: 10 non-working laptops/tablets | `e1_worked_example.csv`, `e1_material_breakdown.csv` |
| E2 | Recovery-efficiency sensitivity (10–95 %) | `e2_efficiency_sensitivity.csv`, `fig_efficiency_sensitivity.png` |
| E3 | Price sensitivity (±40 %: gold, copper, all) | `e3_price_sensitivity.csv`, `fig_price_sensitivity.png` |
| E4 | 100-unit batches of all 12 devices | `e4_device_comparison.csv` |
| E5 | Condition effect and Weibull lifetime | `e5_condition_effect.csv`, `e5_lifetime_laptop.csv` |
| E6 | Monte Carlo, 10,000 runs, seed 42 | `e6_monte_carlo.csv`, `fig_monte_carlo.png` |
| E7 | Composition cross-check against Babbitt et al. | `e7_composition_crosscheck.csv` |

Baseline: efficiency 80 %, non-working, age 5 years, processing ₹25/kg, logistics ₹10/kg. Results are deterministic
(E6 uses a fixed seed), so rerunning gives identical files.

---

## Project structure

```
ewaste_estimator/
├── manage.py
├── requirements.txt
├── config/                  Django settings and URLs
├── recovery/
│   ├── engine.py            Calculation and recovery engine (no Django dependency)
│   ├── data_loader.py       Builds the catalogue from recovery/data/
│   ├── models.py            Material, DeviceType, DeviceComposition, Estimate
│   ├── views.py, urls.py, forms.py, admin.py
│   ├── templates/recovery/  home, history, base
│   ├── data/                Sourced CSV files (see Data)
│   ├── management/commands/seed_data.py
│   └── tests.py             13 tests
├── experiments/run_experiments.py
└── results/                 Generated tables and figures
```

---

## Limitations: read before using the numbers

1. **Unpriced metals:** Fe, Pd, Pt and Co have no price in `prices.csv` and count as zero value, so gross values are lower bounds (especially for smartphones).
2. **Placeholder costs:** processing (₹25/kg) and logistics (₹10/kg) and the condition factors are unsourced defaults. With them, almost every electronics batch is HIGH VIABILITY because gold swamps the costs, so the verdict is decided by the cost inputs. Use recycler quotations before drawing conclusions.
3. **Category averages:** composition is an average per EU-6 category, not per product (for example, the "Screens and monitors" gold content is applied to a 14.7 kg TV). The cross-check (E7) shows it can differ from teardown data by a large factor.
4. **No payability discount:** Ni, Zn, Pb and Sn are valued at full LME price, which overstates alloy-bound metal in refrigerators and air conditioners.
5. **Price snapshot:** prices are dated; Au and Ag are Indian rates including import duty and taxes. Volatilities for Monte Carlo are assumptions.
6. **Lifetimes** are EU-27 values (the UN table has no India figures).
7. **Technical potential, not real-world recovery:** the model assumes efficiency on a collected batch. Real system recovery is far lower (Horta Arduin et al., *Resour. Conserv. Recycl.* 157 (2020): Cu 28 %, Ag 23 %, Au 13 % for screens in France).

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `python: command not found` | Use `python3` and `pip3` |
| `No module named django` | Activate the virtual environment and re-run `pip install -r requirements.txt` |
| `mysqlclient` fails to install | Ignore it; SQLite is the default |
| Device dropdown is empty | Run `python manage.py seed_data` |
| Errors after upgrading from v1 | Delete `db.sqlite3`, then `migrate` and `seed_data` |
| Port 8000 in use | `python manage.py runserver 8080` |

---

## Citation and data licences

- UN *E-waste Statistics Guidelines*, 3rd ed. (Lysaght et al., 2026), doi:10.5281/zenodo.18328494 (CC BY 4.0)
- Babbitt et al., *Scientific Data* 7:251 (2020), doi:10.1038/s41597-020-0573-9
- Horta Arduin et al., *Resour. Conserv. Recycl.* 157:104772 (2020) — used only for the real-world recovery contrast in the paper, not in the code

Prices: IBJA (via goldmeter.in) and LME cash (via westmetall.com).