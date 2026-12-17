from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.core.exceptions import ValidationError
from .security import corporate_email


class CorporateEmailBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, email=None, **kwargs):
        try:
            address = corporate_email(email or username or "")
        except ValidationError:
            return None
        users = list(get_user_model().objects.filter(email__iexact=address)[:2])
        if len(users) != 1:
            get_user_model()().set_password(password or "")
            return None
        user = users[0]
        if user.check_password(password or "") and self.user_can_authenticate(user):
            return user
        return None
