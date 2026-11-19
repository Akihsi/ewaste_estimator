from django.contrib import admin
from .models import DeviceComposition, DeviceType, Estimate, Material


class CompositionInline(admin.TabularInline):
    model = DeviceComposition
    extra = 1


@admin.register(DeviceType)
class DeviceTypeAdmin(admin.ModelAdmin):
    inlines = [CompositionInline]


admin.site.register(Material)
admin.site.register(Estimate)
