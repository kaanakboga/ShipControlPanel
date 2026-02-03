from django.contrib import admin
from .models import GeneralSetting, Ship

@admin.register(GeneralSetting)
class GeneralSettingAdmin(admin.ModelAdmin):
    list_display = ['id', 'name', 'description', 'parameter', 'updated_date', 'create_date']
    search_fields = ['name', 'description', 'parameter']

@admin.register(Ship)
class ShipAdmin(admin.ModelAdmin):
    list_display = [
        'name',
        'ship_type',
        'gt',
        'fuel_type',
        'emission_level',
        'compliance_strategy',
        'ghg_intensity_display',
    ]
    search_fields = ['name', 'ship_type', 'fuel_type']
    list_filter = ['fuel_type', 'compliance_strategy']

    fieldsets = (
        (None, {
            "fields": (
                "name",
                "ship_type",
                "gt",
                "fuel_type",
                "emission_level",
                "compliance_strategy",
            )
        }),
        ("GHG Intensity Inputs (calculation only)", {
            "classes": ("collapse",),
            "fields": (
                "total_ghg_emissions_tco2eq",
                "total_energy_from_fuels_tj",
                "total_shore_power_tj",
                "reward_rfnbo_tj",
                "reward_wind",
            )
        }),
    )

    @admin.display(description="GHG Intensity (gCO2eq/MJ)")
    def ghg_intensity_display(self, obj):
        val = obj.ghg_intensity_gco2eq_per_mj
        if val is None:
            return "-"
        return f"{val:.4f}"
