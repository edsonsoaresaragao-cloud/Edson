from django.contrib import admin
from .models import ImportJob, ImportIssue

admin.site.register([ImportJob, ImportIssue])
