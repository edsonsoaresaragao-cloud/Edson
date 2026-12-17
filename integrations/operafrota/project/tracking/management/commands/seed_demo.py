from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.utils import timezone
from vehicles.models import Vehicle, Region, Supplier
from tracking.models import Stage, Status, CriticalityParameter, Episode


class Command(BaseCommand):
    help = "Cria dados somente fictícios para demonstração."

    def handle(self, *a, **k):
        u = get_user_model().objects.filter(is_superuser=True).first()
        if not u:
            self.stderr.write("Crie um superusuário antes.")
            return
        reg, _ = Region.objects.get_or_create(
            code="NDE-DEMO", defaults={"name": "Região Demonstração"}
        )
        sup, _ = Supplier.objects.get_or_create(
            tax_id="00000000000000",
            defaults={
                "legal_name": "Fornecedor Demonstração",
                "display_name": "Oficina Exemplo",
                "region": reg,
            },
        )
        st, _ = Stage.objects.get_or_create(name="ORÇAMENTO/DIAGNÓSTICO")
        status, _ = Status.objects.get_or_create(
            name="Em diagnóstico", defaults={"stage": st}
        )
        CriticalityParameter.objects.get_or_create(name="Padrão MVP")
        v, _ = Vehicle.objects.get_or_create(
            plate="ABC1D23", defaults={"model": "Veículo Exemplo", "segment": "GF"}
        )
        Episode.objects.get_or_create(
            vehicle=v,
            closed_at=None,
            defaults={
                "service_order": "SS-DEMO-001",
                "region": reg,
                "supplier": sup,
                "stage": st,
                "status": status,
                "entry_at": timezone.now() - timezone.timedelta(days=10),
                "created_by": u,
                "assigned_to": u,
            },
        )
        self.stdout.write(self.style.SUCCESS("Dados fictícios criados."))
