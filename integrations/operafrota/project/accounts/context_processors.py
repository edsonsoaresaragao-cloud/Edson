from .roles import is_operafrota_admin


def operafrota_access(request):
    return {"can_administer_operafrota": is_operafrota_admin(request.user)}
