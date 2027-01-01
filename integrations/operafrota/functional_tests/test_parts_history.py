from datetime import timedelta

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from tracking.models import Episode, Status, Update
from tracking.services import register_update
from tracking.deliveries import confirm_delivery
from . import test_technician_filters as fixtures


class PartsHistoryTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode

    def setUp(self):
        fixtures.TechnicianFilterTests.setUp(self)
        self.parts = Status.objects.create(name="PEÇAS", stage=self.stage)
        self.a1.status = self.parts
        self.a1.save()

    def monitoring(self, **params):
        response = self.client.get(reverse("vehicles:list"), params)
        self.assertEqual(response.status_code, 200)
        return response

    def update(self, episode, comment):
        return register_update(episode=episode, user=self.admin, comment=comment)

    def test_latest_history_uses_date_and_stable_id_tie_break_not_old_parts_text(self):
        current = self.update(self.a1, "FALTAM PARA-CHOQUE DIANTEIRO E FAROL")
        older = self.update(self.a1, "DESCRIÇÃO ANTIGA DO HISTÓRICO")
        Update.objects.filter(pk=older.pk).update(
            created_at=current.created_at - timedelta(days=1)
        )
        self.update(self.b, "TEXTO DE OUTRA PLACA")
        response = self.monitoring(q=self.a1.vehicle.plate)
        self.assertContains(response, "FALTAM PARA-CHOQUE DIANTEIRO E FAROL")
        self.assertNotContains(response, "DESCRIÇÃO ANTIGA DO HISTÓRICO")
        self.assertNotContains(response, "TEXTO DE OUTRA PLACA")
        tied = self.update(self.a1, "Aguardando retorno da oficina")
        Update.objects.filter(pk=tied.pk).update(created_at=current.created_at)
        refreshed = self.monitoring(q=self.a1.vehicle.plate)
        self.assertContains(refreshed, "Aguardando retorno da oficina")
        self.assertNotContains(refreshed, "FALTAM PARA-CHOQUE")

    def test_all_statuses_have_the_same_balloon_and_missing_history_is_explicit(self):
        self.update(self.b, "COMENTÁRIO DE SITUAÇÃO DIFERENTE")
        response = self.monitoring()
        self.assertContains(response, "data-parts-history", count=6)
        self.assertContains(response, "Nenhuma atualização registrada.")
        self.assertContains(response, "COMENTÁRIO DE SITUAÇÃO DIFERENTE")
        for name in (
            "PEÇAS",
            "PECAS",
            " peças ",
            "EM SERVIÇO",
            "ORÇAMENTO/DIAGNÓSTICO",
            "APROVAÇÃO DE ORÇAMENTOS",
        ):
            with self.subTest(name=name):
                self.parts.name = name
                self.parts.save()
                selected = self.monitoring(q=self.a1.vehicle.plate)
                self.assertContains(selected, "data-parts-history", count=1)
                self.assertEqual(
                    selected.context["page"][0].parts_history_tooltip,
                    "Último monitoramento\nNenhuma atualização registrada.",
                )
                self.assertContains(selected, "parts-history-trigger")

    def test_empty_latest_description_does_not_fall_back_to_an_older_update(self):
        for episode in (self.a1, self.b):
            with self.subTest(status=episode.status.name):
                self.update(episode, "NÃO REUTILIZAR LISTA ANTIGA")
                self.update(episode, " \n ")
                response = self.monitoring(q=episode.vehicle.plate)
                self.assertContains(response, "Última atualização sem descrição.")
                self.assertNotContains(response, "NÃO REUTILIZAR LISTA ANTIGA")

    def test_history_is_scoped_to_the_same_episode_when_the_plate_has_two_orders(self):
        self.update(self.a1, "PEÇAS DA PRIMEIRA SS")
        second = Episode.objects.create(
            vehicle=self.a1.vehicle,
            service_order="SS-OUTRA",
            region=self.north,
            supplier=self.supplier_a,
            status=self.status,
            stage=self.stage,
            entry_at=timezone.now(),
            created_by=self.admin,
        )
        self.update(second, "PEÇAS DA SEGUNDA SS")
        response = self.monitoring(q=self.a1.vehicle.plate, ordem="fornecedor_az")
        tips = {
            episode.pk: episode.parts_history_tooltip
            for episode in response.context["page"]
        }
        self.assertEqual(tips[self.a1.pk], "Último monitoramento\nPEÇAS DA PRIMEIRA SS")
        self.assertEqual(tips[second.pk], "Último monitoramento\nPEÇAS DA SEGUNDA SS")

    def test_comment_is_escaped_and_keeps_quotes_line_breaks_and_long_text(self):
        comment = (
            'FAROL "DIREITO" & SUPORTE\n<img src=x onerror="alert(1)"> ' + "A" * 2000
        )
        self.update(self.a1, comment)
        response = self.monitoring(q=self.a1.vehicle.plate)
        self.assertContains(response, "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;")
        self.assertNotContains(response, '<img src=x onerror="alert(1)">')
        self.assertEqual(
            response.context["page"][0].parts_history_tooltip,
            "Último monitoramento\n" + comment,
        )

    def test_unauthorized_or_inactive_history_is_not_rendered(self):
        self.update(self.b, "HISTÓRICO DE OUTRA CARTEIRA")
        self.client.force_login(self.owner)
        self.assertNotContains(self.monitoring(), "HISTÓRICO DE OUTRA CARTEIRA")
        self.update(self.a1, "HISTÓRICO DE PLACA AUSENTE")
        self.a1.bi_present = False
        self.a1.save()
        self.assertNotContains(self.monitoring(), "HISTÓRICO DE PLACA AUSENTE")
        self.client.force_login(self.admin)
        self.b.closed_at = timezone.now()
        self.b.save()
        self.assertNotContains(self.monitoring(), "HISTÓRICO DE OUTRA CARTEIRA")

    def test_full_page_loads_latest_comments_without_one_query_per_row(self):
        for index in range(25):
            episode = self.episode(f"PEC{index:04d}", self.supplier_a)
            episode.status = self.parts if index % 2 else self.status
            episode.save()
            self.update(episode, f"Falta farol {index}")
        with CaptureQueriesContext(connection) as queries:
            response = self.monitoring(fornecedor=self.supplier_a.tax_id)
        self.assertContains(response, "data-parts-history", count=25)
        history_reads = [
            query for query in queries if '"tracking_update"' in query["sql"]
        ]
        self.assertLessEqual(len(history_reads), 2)

    def test_deliveries_use_the_same_balloon_for_a_non_parts_status(self):
        confirm_delivery(
            episode=self.b,
            user=self.admin,
            comment="CONTATO DA ENTREGA EM OUTRO STATUS",
        )
        response = self.client.get(reverse("vehicles:deliveries"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "data-parts-history", count=1)
        self.assertContains(response, "CONTATO DA ENTREGA EM OUTRO STATUS")
        self.assertContains(response, self.b.status.name)
