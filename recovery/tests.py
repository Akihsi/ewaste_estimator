from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from . import data_loader, engine
from .models import DeviceType, Estimate

COMP = [("Copper", 1000, 800, 1.0)]  # 1 kg copper per unit @ ₹800/kg


class EngineTests(TestCase):
    def test_core_formulas(self):
        # 10 units x 1 kg = 10 kg; 80% recovery -> 8 kg; gross = 8 x 800 = 6400
        r = engine.estimate(COMP, 2.0, 10, "working", 0, 0.8, 10, 5, with_simulator=False)
        self.assertAlmostEqual(r.materials.loc[0, "recoverable_kg"], 8.0)
        self.assertAlmostEqual(r.gross_value, 6400)
        # weight = 20 kg -> processing 200, logistics 100
        self.assertAlmostEqual(r.processing_cost, 200)
        self.assertAlmostEqual(r.logistics_cost, 100)
        self.assertAlmostEqual(r.net_value, 6100)
        self.assertEqual(r.viability, "HIGH VIABILITY")

    def test_classification(self):
        self.assertEqual(engine.classify(1000, 600), "HIGH VIABILITY")
        self.assertEqual(engine.classify(1000, 300), "MARGINAL")
        self.assertEqual(engine.classify(1000, 100), "LOW VIABILITY")
        self.assertEqual(engine.classify(1000, -50), "LOW VIABILITY")
        self.assertEqual(engine.classify(0, 0), "LOW VIABILITY")

    def test_higher_efficiency_gives_higher_net(self):
        r = engine.estimate(COMP, 2.0, 10, "non_working", 5, 0.8, 10, 5)
        nets = [s["net"] for s in r.simulator]
        self.assertEqual([s["rate_pct"] for s in r.simulator], [60, 80, 95])
        self.assertEqual(nets, sorted(nets))

    def test_damaged_recovers_less(self):
        a = engine.estimate(COMP, 2, 10, "working", 0, 0.8, 0, 0, False).gross_value
        b = engine.estimate(COMP, 2, 10, "damaged", 0, 0.8, 0, 0, False).gross_value
        self.assertLess(b, a)

    def test_age_has_no_recovery_penalty_by_default(self):
        a = engine.estimate(COMP, 2, 10, "working", 0, 0.8, 0, 0, False).gross_value
        b = engine.estimate(COMP, 2, 10, "working", 20, 0.8, 0, 0, False).gross_value
        self.assertAlmostEqual(a, b)

    def test_break_even_gives_zero_net(self):
        r = engine.estimate(COMP, 2.0, 10, "working", 0, 0.8, 100, 50, False)   # gross 6400, cost 3000
        self.assertAlmostEqual(r.break_even_efficiency, 0.8 * 3000 / 6400, places=4)
        z = engine.estimate(COMP, 2.0, 10, "working", 0, r.break_even_efficiency, 100, 50, False)
        self.assertAlmostEqual(z.net_value, 0, delta=0.5)

    def test_monte_carlo_reproducible_and_sane(self):
        a = engine.monte_carlo(COMP, {"Copper": 0.2}, 2.0, 10, "working", 0, 0.8, 10, 5, runs=200, seed=1)
        b = engine.monte_carlo(COMP, {"Copper": 0.2}, 2.0, 10, "working", 0, 0.8, 10, 5, runs=200, seed=1)
        self.assertEqual(a["mean"], b["mean"]); self.assertLess(a["p5"], a["p95"])


class DataTests(TestCase):
    def test_laptop_gold_from_un_annex7_and_annex6(self):
        cat = data_loader.build_catalog()
        d = cat["devices"]["0303"]
        self.assertAlmostEqual(d["weight_kg"], 1.35)                      # Annex 6, 2024
        self.assertAlmostEqual(d["grams"]["Au"], 28.6 * 1.35 / 1000, places=4)   # Annex 7 Cat2 x weight
        self.assertEqual(d["eu6"], "Screens and monitors")

    def test_smartphone_uses_table27_override(self):
        d = data_loader.build_catalog()["devices"]["0306"]
        self.assertAlmostEqual(d["grams"]["Au"], 185 * 0.08 / 1000, places=5)

    def test_only_priced_materials_used_and_prices_have_sources(self):
        cat = data_loader.build_catalog()
        for m in cat["materials"].values():
            self.assertGreater(m["price"], 0); self.assertTrue(m["source"]); self.assertTrue(m["date"])
        self.assertIn("Pd", cat["unpriced"])

    def test_weibull(self):
        self.assertAlmostEqual(data_loader.weibull_cdf(0, 2, 10), 0)
        self.assertAlmostEqual(data_loader.weibull_cdf(data_loader.weibull_median(2, 10), 2, 10), 0.5)


class ViewTests(TestCase):
    def setUp(self):
        call_command("seed_data", verbosity=0)

    def test_estimate_flow_saves_and_renders(self):
        dev = DeviceType.objects.get(unu_key="0303")
        resp = self.client.post(reverse("home"), {
            "device": dev.pk, "quantity": 10, "condition": "non_working", "age_years": 5,
            "recovery_efficiency": 80, "processing_cost_per_kg": 25, "logistics_cost_per_kg": 10})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Net recovery value")
        self.assertEqual(Estimate.objects.count(), 1)

    def test_api_history_export(self):
        dev = DeviceType.objects.get(unu_key="0303")
        r = self.client.get(reverse("simulate_api"), {"device": dev.pk, "quantity": 10,
                            "recovery_efficiency": 95, "processing_cost_per_kg": 25,
                            "logistics_cost_per_kg": 10})
        self.assertIn("net", r.json())
        self.assertEqual(self.client.get(reverse("simulate_api"), {"device": dev.pk, "quantity": "x"}).status_code, 400)
        self.assertEqual(self.client.get(reverse("history")).status_code, 200)
        self.assertEqual(self.client.get(reverse("export_csv")).status_code, 200)
