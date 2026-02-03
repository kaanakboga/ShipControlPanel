from django.db import models
from decimal import Decimal, InvalidOperation

# General Settings Model
class GeneralSetting(models.Model):
    name = models.CharField(
        default='',
        max_length=255,
        blank=True,
    )
    description = models.CharField(
        default='',
        max_length=254,
        blank=True,
    )
    parameter = models.CharField(
        default='',
        max_length=254,
        blank=True,
    )
    updated_date = models.DateTimeField(
        auto_now=True,
        blank=True,
    )
    create_date = models.DateTimeField(
        auto_now_add=True,
        blank=True,
    )


# Ship Model
class Ship(models.Model):
    name = models.CharField(max_length=255)
    ship_type = models.CharField(max_length=255)
    gt = models.IntegerField()
    fuel_type = models.CharField(max_length=255)
    emission_level = models.DecimalField(max_digits=10, decimal_places=2)
    compliance_strategy = models.CharField(max_length=255)

    # --- GHG Intensity inputs (only for calculation) ---
    total_ghg_emissions_tco2eq = models.DecimalField(
        max_digits=18, decimal_places=6, null=True, blank=True,
        help_text="Total GHG emissions [tCO2eq]"
    )
    total_energy_from_fuels_tj = models.DecimalField(
        max_digits=18, decimal_places=6, null=True, blank=True,
        help_text="Total energy from fuels [TJ]"
    )
    total_shore_power_tj = models.DecimalField(
        max_digits=18, decimal_places=6, null=True, blank=True,
        help_text="Total shore power [TJ]"
    )
    reward_rfnbo_tj = models.DecimalField(
        max_digits=18, decimal_places=6, null=True, blank=True,
        help_text="Reward_RFNBO [TJ]"
    )
    reward_wind = models.DecimalField(
        max_digits=10, decimal_places=6, null=True, blank=True,
        help_text="Reward_wind multiplier [-]"
    )

    @property
    def ghg_intensity_gco2eq_per_mj(self):
        """
        GHG intensity [gCO2eq/MJ] =
        Total GHG emissions [tCO2eq] /
        (Total energy from fuels [TJ] + Total shore power [TJ] + Reward_RFNBO [TJ])
        * Reward_wind
        """
        try:
            if self.total_ghg_emissions_tco2eq is None:
                return None

            denom = (self.total_energy_from_fuels_tj or Decimal("0")) \
                    + (self.total_shore_power_tj or Decimal("0")) \
                    + (self.reward_rfnbo_tj or Decimal("0"))

            if denom == 0:
                return None

            wind = self.reward_wind if self.reward_wind is not None else Decimal("1")
            return (self.total_ghg_emissions_tco2eq / denom) * wind

        except (InvalidOperation, ZeroDivisionError):
            return None

    def __str__(self):
        return f"{self.name} ({self.ship_type})"
