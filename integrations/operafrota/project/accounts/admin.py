from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from .forms import FreeTextAdminCreationForm, FreeTextUserChangeForm
from .models import Team, UserProfile

admin.site.register([Team, UserProfile])

# Keep names created through OperaFrota editable in Django's native admin too.
if admin.site.is_registered(User):
    admin.site.unregister(User)


@admin.register(User)
class OperaFrotaUserAdmin(UserAdmin):
    add_form = FreeTextAdminCreationForm
    form = FreeTextUserChangeForm
