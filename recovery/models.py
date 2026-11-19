from django.db import models


class Material(models.Model):
    """A recoverable material and its market price (INR per kg)."""
    name = models.CharField(max_length=60, unique=True)
    symbol = models.CharField(max_length=4, blank=True)
    price_per_kg = models.DecimalField(max_digits=12, decimal_places=2)
    price_date = models.CharField(max_length=12, blank=True)
    price_source = models.CharField(max_length=200, blank=True)
    volatility = models.FloatField(default=0.2, help_text="Assumed annual log-price volatility (Monte Carlo).")
    recovery_factor = models.DecimalField(
        max_digits=4, decimal_places=3, default=1.0,
        help_text="How easy this material is to recover relative to the batch "
                  "recovery efficiency (1.0 = same, 0.9 = 10% harder).")

    def __str__(self):
        return self.name


class DeviceType(models.Model):
    name = models.CharField(max_length=60, unique=True)
    avg_weight_kg = models.DecimalField(max_digits=7, decimal_places=3)
    unu_key = models.CharField(max_length=4, blank=True)
    eu6_category = models.CharField(max_length=60, blank=True)
    lifetime_alpha = models.FloatField(null=True, blank=True, help_text="Weibull shape (EU-27, UN Annex 5a)")
    lifetime_beta = models.FloatField(null=True, blank=True, help_text="Weibull scale, years (EU-27, UN Annex 5a)")
    composition_source = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return self.name


class DeviceComposition(models.Model):
    """Grams of a material found in ONE unit of a device type."""
    device = models.ForeignKey(DeviceType, on_delete=models.CASCADE, related_name="composition")
    material = models.ForeignKey(Material, on_delete=models.CASCADE)
    grams_per_unit = models.DecimalField(max_digits=14, decimal_places=6)

    class Meta:
        unique_together = ("device", "material")

    def __str__(self):
        return f"{self.device} - {self.material}: {self.grams_per_unit} g"


class Estimate(models.Model):
    """A saved estimation run (inputs + results) for the report/history."""
    created = models.DateTimeField(auto_now_add=True)
    device = models.ForeignKey(DeviceType, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    condition = models.CharField(max_length=20)
    age_years = models.PositiveIntegerField()
    recovery_efficiency = models.DecimalField(max_digits=4, decimal_places=3)
    processing_cost_per_kg = models.DecimalField(max_digits=10, decimal_places=2)
    logistics_cost_per_kg = models.DecimalField(max_digits=10, decimal_places=2)
    gross_value = models.DecimalField(max_digits=14, decimal_places=2)
    processing_cost = models.DecimalField(max_digits=14, decimal_places=2)
    logistics_cost = models.DecimalField(max_digits=14, decimal_places=2)
    net_value = models.DecimalField(max_digits=14, decimal_places=2)
    break_even_efficiency = models.FloatField(null=True, blank=True)
    viability = models.CharField(max_length=20)

    class Meta:
        ordering = ["-created"]

    def __str__(self):
        return f"{self.quantity} x {self.device} ({self.viability})"
