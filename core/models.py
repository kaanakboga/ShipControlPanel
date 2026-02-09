from django.db import models
from decimal import Decimal, InvalidOperation


class GeneralSetting(models.Model):
    name = models.CharField(default="", max_length=255, blank=True)
    description = models.CharField(default="", max_length=254, blank=True)
    parameter = models.CharField(default="", max_length=254, blank=True)
    updated_date = models.DateTimeField(auto_now=True, blank=True)
    create_date = models.DateTimeField(auto_now_add=True, blank=True)

    def __str__(self):
        return self.name


class Ship(models.Model):
    name = models.CharField(max_length=255)
    ship_type = models.CharField(max_length=255)
    gt = models.IntegerField()
    fuel_type = models.CharField(max_length=255)
    emission_level = models.DecimalField(max_digits=10, decimal_places=2)
    compliance_strategy = models.CharField(max_length=255)

    def __str__(self):
        return f"{self.name} ({self.ship_type})"


from django.db import models
from decimal import Decimal, InvalidOperation


class Fuel(models.Model):
    fuel_class = models.CharField(max_length=100, blank=True, default="")
    fuel_type = models.CharField(max_length=255, unique=True)
    lhv_mj_per_kg = models.DecimalField(max_digits=12, decimal_places=6)
    wtw_total_gco2e_per_mj = models.DecimalField(max_digits=12, decimal_places=6)

    # opsiyonel alanlar
    cf_gco2_per_gfuel = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    ttw_co2_gco2_per_mj = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    wtt_plus_nonco2_gco2e_per_mj = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)

    def __str__(self):
        return self.fuel_type


class Port(models.Model):
    code = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=255)
    country = models.CharField(max_length=2, blank=True, default="")
    is_eu = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.code} - {self.name}"


class VoyageLeg(models.Model):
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

    @property
    def route_leg(self):
        return f"{self.departure_port.code}-{self.arrival_port.code}"

    @property
    def route_leg_type(self):
        dep_eu = self.departure_port.is_eu
        arr_eu = self.arrival_port.is_eu
        if dep_eu and arr_eu:
            return "EU/EU"
        if dep_eu and not arr_eu:
            return "EU/non EU"
        if not dep_eu and arr_eu:
            return "EU/non EU"
        return "non EU/non EU"

    @property
    def scope_factor(self):
        t = self.route_leg_type
        if t == "EU/EU":
            return Decimal("1")
        if t == "EU/non EU":
            return Decimal("0.5")
        return None  # non EU/non EU => hesap yok

    @property
    def total_ghg_gco2e(self):
        scope = self.scope_factor
        if scope is None:
            return None

        total = Decimal("0")
        for item in self.fuel_items.select_related("fuel").all():
            if not item.amount_kg or item.amount_kg == 0:
                continue
            total += (
                item.amount_kg
                * item.fuel.lhv_mj_per_kg
                * item.fuel.wtw_total_gco2e_per_mj
            )

        return total * scope

    @property
    def total_ghg_tco2e(self):
        val = self.total_ghg_gco2e
        if val is None:
            return None
        return val / Decimal("1000000")

    def __str__(self):
        return f"{self.vrn} {self.route_leg}"


class VoyageLegFuel(models.Model):
    voyage_leg = models.ForeignKey(VoyageLeg, on_delete=models.CASCADE, related_name="fuel_items")
    fuel = models.ForeignKey(Fuel, on_delete=models.PROTECT)
    amount_kg = models.DecimalField(max_digits=18, decimal_places=3, default=0)

    class Meta:
        unique_together = ("voyage_leg", "fuel")

    def __str__(self):
        return f"{self.voyage_leg.vrn} - {self.fuel.fuel_type} ({self.amount_kg} kg)"
