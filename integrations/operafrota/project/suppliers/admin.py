from django.contrib import admin
from .models import SupplierVisit, NPSSnapshot

admin.site.register([SupplierVisit, NPSSnapshot])
