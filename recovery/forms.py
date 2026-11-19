from django import forms

from .engine import CONDITION_LABELS
from .models import DeviceType


class EstimateForm(forms.Form):
    device = forms.ModelChoiceField(DeviceType.objects.all(), label="Device type")
    quantity = forms.IntegerField(min_value=1, max_value=1_000_000, initial=10, label="Number of units")
    condition = forms.ChoiceField(choices=list(CONDITION_LABELS.items()), initial="non_working")
    age_years = forms.IntegerField(min_value=0, max_value=30, initial=5, label="Average age (years)")
    recovery_efficiency = forms.IntegerField(min_value=1, max_value=100, initial=80,
                                             label="Recovery efficiency (%)")
    processing_cost_per_kg = forms.DecimalField(min_value=0, decimal_places=2, initial=25,
                                                label="Processing cost (₹/kg)")
    logistics_cost_per_kg = forms.DecimalField(min_value=0, decimal_places=2, initial=10,
                                               label="Logistics cost (₹/kg)")
