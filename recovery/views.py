import csv

from django.db.models import Count, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render

from . import data_loader, engine
from .forms import EstimateForm
from .models import DeviceType, Estimate


def _composition(device):
    return [(c.material.name, c.grams_per_unit, c.material.price_per_kg, c.material.recovery_factor)
            for c in device.composition.select_related("material")]


def _run(cd):
    device = cd["device"]
    res = engine.estimate(
        _composition(device), device.avg_weight_kg, cd["quantity"], cd["condition"],
        cd["age_years"], cd["recovery_efficiency"] / 100,
        cd["processing_cost_per_kg"], cd["logistics_cost_per_kg"])
    return device, res


def home(request):
    """Input form + result report with charts (Dashboard & Recovery Report)."""
    form = EstimateForm(request.POST or None)
    ctx = {"form": form}
    if request.method == "POST" and form.is_valid():
        cd = form.cleaned_data
        device, res = _run(cd)
        lifetime = None
        if device.lifetime_alpha and device.lifetime_beta:
            lifetime = dict(median=round(data_loader.weibull_median(device.lifetime_alpha, device.lifetime_beta), 1),
                            discarded_pct=round(100 * data_loader.weibull_cdf(
                                cd["age_years"], device.lifetime_alpha, device.lifetime_beta), 1))
        saved = Estimate.objects.create(
            device=device, quantity=cd["quantity"], condition=cd["condition"],
            age_years=cd["age_years"], recovery_efficiency=cd["recovery_efficiency"] / 100,
            processing_cost_per_kg=cd["processing_cost_per_kg"],
            logistics_cost_per_kg=cd["logistics_cost_per_kg"],
            gross_value=res.gross_value, processing_cost=res.processing_cost,
            logistics_cost=res.logistics_cost, net_value=res.net_value,
            break_even_efficiency=res.break_even_efficiency, viability=res.viability)
        mats = res.materials.sort_values("gross_value", ascending=False)
        ctx.update(
            result=res, device=device, saved=saved, lifetime=lifetime,
            condition_label=engine.CONDITION_LABELS[cd["condition"]],
            material_rows=mats.to_dict("records"),
            chart={
                "labels": list(mats["material"]),
                "values": [round(v, 2) for v in mats["gross_value"]],
                "waterfall": {
                    "labels": ["Gross value", "Processing", "Logistics", "Net value"],
                    "values": [res.gross_value, -res.processing_cost, -res.logistics_cost, res.net_value]},
                "sim_labels": [f"{s['rate_pct']}%" for s in res.simulator],
                "sim_values": [s["net"] for s in res.simulator],
            })
    return render(request, "recovery/home.html", ctx)


def history(request):
    stats = Estimate.objects.aggregate(runs=Count("id"), total_net=Sum("net_value"))
    by_viability = list(Estimate.objects.values("viability").annotate(n=Count("id")))
    return render(request, "recovery/history.html", {
        "estimates": Estimate.objects.select_related("device")[:100],
        "stats": stats, "by_viability": by_viability})


def export_csv(request):
    resp = HttpResponse(content_type="text/csv")
    resp["Content-Disposition"] = 'attachment; filename="recovery_estimates.csv"'
    w = csv.writer(resp)
    w.writerow(["Date", "Device", "Units", "Condition", "Age", "Efficiency", "Gross", "Processing",
                "Logistics", "Net", "Viability"])
    for e in Estimate.objects.select_related("device"):
        w.writerow([e.created.strftime("%Y-%m-%d %H:%M"), e.device, e.quantity, e.condition, e.age_years,
                    e.recovery_efficiency, e.gross_value, e.processing_cost, e.logistics_cost,
                    e.net_value, e.viability])
    return resp


def simulate_api(request):
    """JSON endpoint for the live What-If slider: /api/simulate/?device=1&quantity=10&..."""
    device = get_object_or_404(DeviceType, pk=request.GET.get("device"))
    try:
        q = int(request.GET.get("quantity", 1))
        age = int(request.GET.get("age_years", 0))
        pc = float(request.GET.get("processing_cost_per_kg", 0))
        lc = float(request.GET.get("logistics_cost_per_kg", 0))
        eff = float(request.GET.get("recovery_efficiency", 80)) / 100
    except ValueError:
        return JsonResponse({"error": "invalid number"}, status=400)
    cond = request.GET.get("condition", "non_working")
    if cond not in engine.CONDITIONS or q < 1:
        return JsonResponse({"error": "invalid input"}, status=400)
    res = engine.estimate(_composition(device), device.avg_weight_kg, q, cond, age, eff, pc, lc,
                          with_simulator=False)
    return JsonResponse({"break_even": res.break_even_efficiency, "gross": res.gross_value, "processing": res.processing_cost,
                         "logistics": res.logistics_cost, "net": res.net_value,
                         "viability": res.viability})
