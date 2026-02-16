from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Optional

from django.db import models


class GeneralSetting(models.Model):
    name = models.CharField(default="", max_length=255, blank=True)
    description = models.CharField(default="", max_length=254, blank=True)
    parameter = models.CharField(default="", max_length=254, blank=True)
    updated_date = models.DateTimeField(auto_now=True, blank=True)
    create_date = models.DateTimeField(auto_now_add=True, blank=True)

    def __str__(self) -> str:
        return self.name


class Ship(models.Model):
    name = models.CharField(max_length=255)
    ship_type = models.CharField(max_length=255)
    gt = models.IntegerField()
    fuel_type = models.CharField(max_length=255)
    emission_level = models.DecimalField(max_digits=10, decimal_places=2)
    compliance_strategy = models.CharField(max_length=255)

    def __str__(self) -> str:
        return f"{self.name} ({self.ship_type})"


class Fuel(models.Model):
    # CSV ile birebir alanlar
    fuel_class = models.CharField(max_length=100, blank=True, default="")
    fuel_type = models.CharField(max_length=255, unique=True)
    lhv_mj_per_kg = models.DecimalField(max_digits=12, decimal_places=6)          # MJ/kg
    wtw_total_gco2e_per_mj = models.DecimalField(max_digits=12, decimal_places=6) # gCO2e/MJ

    # opsiyonel alanlar
    cf_gco2_per_gfuel = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    ttw_co2_gco2_per_mj = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    wtt_plus_nonco2_gco2e_per_mj = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)

    def __str__(self) -> str:
        return self.fuel_type


class Port(models.Model):
    code = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=255)
    country = models.CharField(max_length=2, blank=True, default="")
    is_eu = models.BooleanField(default=False)

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class VoyageLeg(models.Model):
    # Yeni tablo için alanlar
    voyage_report_type_name = models.CharField(max_length=120, blank=True, default="")
    distance = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)

    vrn = models.CharField(max_length=20, unique=True, blank=True)

    departure_port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="departures")
    arrival_port = models.ForeignKey(Port, on_delete=models.PROTECT, related_name="arrivals")

    departure_dt = models.DateTimeField()
    arrival_dt = models.DateTimeField()

    created_at = models.DateTimeField(auto_now_add=True)

    # çoklu yakıt ilişkisi
    fuels = models.ManyToManyField(Fuel, through="VoyageLegFuel", related_name="voyage_legs")

    def save(self, *args, **kwargs):
        if not self.vrn:
            last = VoyageLeg.objects.order_by("-id").first()
            next_no = (last.id + 1) if last else 1
            self.vrn = f"UART-{next_no:06d}"
        super().save(*args, **kwargs)

        # admin inline üzerinden yakıt eklenince cache bozulmasın
        if hasattr(self, "_fuel_amount_cache"):
            delattr(self, "_fuel_amount_cache")

    # ---------- Route / Scope ----------

    @property
    def route_leg(self) -> str:
        return f"{self.departure_port.code}-{self.arrival_port.code}"

    @property
    def route_leg_type(self) -> str:
        dep_eu = self.departure_port.is_eu
        arr_eu = self.arrival_port.is_eu
        if dep_eu and arr_eu:
            return "EU/EU"
        if dep_eu and not arr_eu:
            return "EU/non EU"
        if (not dep_eu) and arr_eu:
            return "non EU/EU"
        return "non EU/non EU"

    @property
    def scope_factor(self) -> Optional[Decimal]:
        # EU/EU => 1
        # EU/non EU => 0.5
        # non EU/EU => 0.5
        # non EU/non EU => None (hesap yok)
        t = self.route_leg_type
        if t == "EU/EU":
            return Decimal("1")
        if t in ("EU/non EU", "non EU/EU"):
            return Decimal("0.5")
        return None

    # ---------- Helpers (HFO/LFO/MGO/VLSFO) ----------

    _FUEL_KEY_MAP = {
        "HFO": ["HFO (Heavy Fuel Oil)", "HFO"],
        "LFO": ["LFO (Light Fuel Oil)", "LFO"],
        "MGO": ["MGO / MDO", "MGO", "MDO"],
        "VLSFO": ["VLSFO (Very Low Sulfur Fuel Oil)", "VLSFO"],
    }

    def _build_fuel_amount_cache(self) -> dict[str, Decimal]:
        cache = {k: Decimal("0") for k in self._FUEL_KEY_MAP.keys()}

        qs = self.fuel_items.select_related("fuel").all()
        for item in qs:
            if not item.fuel:
                continue
            amt = item.amount_kg or Decimal("0")
            if amt == 0:
                continue

            ft = (item.fuel.fuel_type or "").strip()
            for k, names in self._FUEL_KEY_MAP.items():
                if ft in names:
                    cache[k] += amt
                    break

        return cache

    def _fuel_amount_kg_by_key(self, key: str) -> Decimal:
        if not hasattr(self, "_fuel_amount_cache"):
            self._fuel_amount_cache = self._build_fuel_amount_cache()
        return self._fuel_amount_cache.get(key, Decimal("0"))

    def _fuel_energy_mj_by_key(self, key: str) -> Optional[Decimal]:
        """
        Energy(MJ) = fuel_kg * LHV(MJ/kg) * scope
        non EU/non EU => None
        """
        scope = self.scope_factor
        if scope is None:
            return None

        names = self._FUEL_KEY_MAP.get(key, [])
        if not names:
            return Decimal("0")

        total_kg = Decimal("0")
        lhv = None

        for item in self.fuel_items.select_related("fuel").all():
            if not item.fuel:
                continue
            ft = (item.fuel.fuel_type or "").strip()
            if ft in names:
                total_kg += (item.amount_kg or Decimal("0"))
                lhv = item.fuel.lhv_mj_per_kg

        if lhv is None:
            return Decimal("0")

        try:
            return (total_kg * lhv) * scope
        except (InvalidOperation, ZeroDivisionError):
            return None

    # ---------- Totals (kg) ----------

    @property
    def total_hfo_kg(self) -> Decimal:
        return self._fuel_amount_kg_by_key("HFO")

    @property
    def total_lfo_kg(self) -> Decimal:
        return self._fuel_amount_kg_by_key("LFO")

    @property
    def total_mgo_kg(self) -> Decimal:
        return self._fuel_amount_kg_by_key("MGO")

    @property
    def total_vlsfo_kg(self) -> Decimal:
        return self._fuel_amount_kg_by_key("VLSFO")

    # ---------- Energies (MJ) ----------

    @property
    def hfo_energy_mj(self) -> Optional[Decimal]:
        return self._fuel_energy_mj_by_key("HFO")

    @property
    def lfo_energy_mj(self) -> Optional[Decimal]:
        return self._fuel_energy_mj_by_key("LFO")

    @property
    def mgo_energy_mj(self) -> Optional[Decimal]:
        return self._fuel_energy_mj_by_key("MGO")

    @property
    def vlsfo_energy_mj(self) -> Optional[Decimal]:
        return self._fuel_energy_mj_by_key("VLSFO")

    # ---------- Total GHG ----------

    @property
    def total_ghg_gco2e(self) -> Optional[Decimal]:
        """
        Total GHG = scope * SUM( amount_kg * LHV(MJ/kg) * WtW(gCO2e/MJ) )
        non EU/non EU => None
        """
        scope = self.scope_factor
        if scope is None:
            return None

        total = Decimal("0")
        for item in self.fuel_items.select_related("fuel").all():
            if not item.fuel:
                continue
            amt = item.amount_kg or Decimal("0")
            if amt == 0:
                continue

            try:
                total += (
                    amt
                    * item.fuel.lhv_mj_per_kg
                    * item.fuel.wtw_total_gco2e_per_mj
                )
            except (InvalidOperation, ZeroDivisionError):
                return None

        return total * scope

    @property
    def total_ghg_tco2e(self) -> Optional[Decimal]:
        """
        gCO2e -> tCO2e (1 t = 1,000,000 g)
        """
        val = self.total_ghg_gco2e
        if val is None:
            return None
        return val / Decimal("1000000")

    def __str__(self) -> str:
        return f"{self.vrn} {self.route_leg}"


class VoyageLegFuel(models.Model):
    voyage_leg = models.ForeignKey(VoyageLeg, on_delete=models.CASCADE, related_name="fuel_items")
    fuel = models.ForeignKey(Fuel, on_delete=models.PROTECT)
    amount_kg = models.DecimalField(max_digits=18, decimal_places=3, default=0)

    class Meta:
        unique_together = ("voyage_leg", "fuel")

    def __str__(self) -> str:
        return f"{self.voyage_leg.vrn} - {self.fuel.fuel_type} ({self.amount_kg} kg)"
