from django.core.management.base import BaseCommand
from django.contrib.auth.models import Group, Permission


class Command(BaseCommand):
    help = "Cria grupos e permissões iniciais."

    def handle(self, *a, **k):
        specs = {
            "ADMINISTRADOR": Permission.objects.all(),
            "GESTOR": Permission.objects.filter(
                codename__in=[
                    "view_episode",
                    "add_episode",
                    "change_episode",
                    "reopen_episode",
                    "view_all_episodes",
                    "export_episode",
                    "add_update",
                    "view_update",
                    "view_vehicle",
                    "add_vehicle",
                    "change_vehicle",
                    "view_importjob",
                    "add_importjob",
                    "change_importjob",
                    "view_auditevent",
                    "add_suppliervisit",
                    "view_suppliervisit",
                    "view_npssnapshot",
                ]
            ),
            "RESPONSAVEL_OPERADOR": Permission.objects.filter(
                codename__in=[
                    "view_episode",
                    "add_update",
                    "view_update",
                    "view_vehicle",
                ]
            ),
        }
        for name, perms in specs.items():
            g, _ = Group.objects.get_or_create(name=name)
            g.permissions.set(perms)
            self.stdout.write(self.style.SUCCESS(name))
