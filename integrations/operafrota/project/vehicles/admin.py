from django.contrib import admin
from .models import Vehicle, Region, Unit, Supplier

admin.site.register([Vehicle, Region, Unit, Supplier])
