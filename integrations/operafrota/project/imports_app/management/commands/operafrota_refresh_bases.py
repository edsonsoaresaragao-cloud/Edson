from django.core.management.base import BaseCommand

from imports_app.recovery import refresh_saved_bases


class Command(BaseCommand):
    help = "Recupera as duas últimas bases e atualiza ramos a partir de planilhas confirmadas salvas."

    def handle(self, *args, **options):
        result = refresh_saved_bases()
        self.stdout.write(
            f"Bases recuperadas: {result['restored']}; ramos atualizados: {result['branches']}; "
            f"bases sem arquivo compatível: {result['unavailable']}; "
            f"dados de veículos atualizados: {result['vehicle_details']}."
        )
