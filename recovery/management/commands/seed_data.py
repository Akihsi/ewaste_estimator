from django.core.management.base import BaseCommand

from recovery.data_loader import build_catalog
from recovery.models import DeviceComposition, DeviceType, Material


class Command(BaseCommand):
    help = "Load materials, prices and device compositions from the sourced data files (recovery/data/)."

    def handle(self, *args, **opts):
        cat = build_catalog()
        mats = {}
        for sym, m in cat["materials"].items():
            mats[sym], _ = Material.objects.update_or_create(name=m["name"], defaults=dict(
                symbol=sym, price_per_kg=m["price"], price_date=m["date"], price_source=m["source"][:200],
                volatility=m["volatility"]))
        for key, d in cat["devices"].items():
            dev, _ = DeviceType.objects.update_or_create(name=d["name"], defaults=dict(
                avg_weight_kg=d["weight_kg"], unu_key=key, eu6_category=d["eu6"], lifetime_alpha=d["alpha"],
                lifetime_beta=d["beta"], composition_source=d["source"][:200]))
            for sym, grams in d["grams"].items():
                DeviceComposition.objects.update_or_create(device=dev, material=mats[sym],
                                                           defaults={"grams_per_unit": round(grams, 6)})
        self.stdout.write(self.style.SUCCESS(f"Loaded {len(mats)} priced materials, {len(cat['devices'])} devices."))
        if cat["unpriced"]:
            self.stdout.write(self.style.WARNING("No price (excluded from value): " + ", ".join(cat["unpriced"])))
