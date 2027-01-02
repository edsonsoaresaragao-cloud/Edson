from django.core.management.base import BaseCommand

from imports_app.recovery import refresh_saved_bases
from imports_app.first_bases import refresh_first_daily_bases
from suppliers.technician_links import reconcile_technician_links


class Command(BaseCommand):
    help = "Recupera bases e dados dos veículos e salva os primeiros arquivos diários para evolução."

    def handle(self, *args, **options):
        result = refresh_saved_bases()
        first = refresh_first_daily_bases()
        links = reconcile_technician_links()
        self.stdout.write(
            f"Bases recuperadas: {result['restored']}; ramos atualizados: {result['branches']}; "
            f"bases sem arquivo compatível: {result['unavailable']}; "
            f"dados de veículos atualizados: {result['vehicle_details']}; "
            f"primeiras bases salvas: {first['saved']}; "
            f"primeiros arquivos indisponíveis: {first['unavailable']}; "
            f"CNPJs vinculados a técnicos: {links['linked']}; "
            f"referências antigas associadas ao cadastro: {links['repaired']}."
        )
