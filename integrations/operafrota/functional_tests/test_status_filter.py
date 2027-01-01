import csv
from io import StringIO
from urllib.parse import parse_qs, urlsplit

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from tracking.deliveries import confirm_delivery
from tracking.models import Episode, Status
from . import test_technician_filters as fixtures


class StatusFilterTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode

    def setUp(self):
        fixtures.TechnicianFilterTests.setUp(self)
        self.parts = Status.objects.create(name="PEÇAS", stage=self.stage)
        self.service = Status.objects.create(name="EM SERVIÇO", stage=self.stage)
        self.private = Status.objects.create(name="APROVAÇÃO PRIVADA", stage=self.stage)
        for episode, status, days in (
            (self.a1, self.parts, 65),
            (self.a2, self.service, 30),
            (self.legacy, self.service, 10),
            (self.b, self.private, 20),
        ):
            episode.status = status
            episode.bi_idle_days = days
            episode.save()

    def monitoring(self, params=None):
        response = self.client.get(reverse("vehicles:list"), params or {})
        self.assertEqual(response.status_code, 200)
        return response

    def ids(self, response):
        return {episode.pk for episode in response.context["page"]}

    def test_header_options_cover_the_current_portfolio_and_no_selection_keeps_all_rows(
        self,
    ):
        response = self.monitoring()
        self.assertEqual(response.context["page"].paginator.count, 6)
        self.assertEqual(response.context["filtered_plate_count"], 6)
        self.assertEqual(
            {option["value"] for option in response.context["status_filter_options"]},
            {
                str(status.pk)
                for status in (self.parts, self.service, self.private, self.status)
            },
        )
        self.assertContains(response, 'aria-label="Filtrar por status"')
        self.assertContains(response, "data-monitor-status-filter")
        self.assertContains(response, "data-parts-history", count=6)
        self.assertEqual(response.context["status_filter_values"], [])

    def test_multiple_statuses_are_unioned_and_plate_counts_follow_the_result(self):
        response = self.monitoring(
            {"status": [self.parts.pk, self.service.pk, f"00{self.parts.pk}"]}
        )
        self.assertEqual(self.ids(response), {self.a1.pk, self.a2.pk, self.legacy.pk})
        self.assertEqual(
            response.context["status_filter_values"],
            [str(self.parts.pk), str(self.service.pk)],
        )
        self.assertEqual(response.context["filtered_plate_count"], 3)
        self.assertEqual(
            response.context["filtered_segment_counts"],
            {"RAC": 1, "GF": 2, "ASSINATURA": 0},
        )
        self.assertEqual(
            set(response.context["status_filter_labels"]), {"PEÇAS", "EM SERVIÇO"}
        )

    def test_status_intersects_each_existing_filter_and_retains_empty_selected_choices(
        self,
    ):
        cases = [
            ({"regiao": self.south.pk}, {self.a2.pk}),
            ({"tecnico": fixtures.TECHNICIAN}, {self.a1.pk, self.a2.pk}),
            ({"fornecedor": self.supplier_a.tax_id}, {self.a1.pk}),
            ({"segmento": "RAC"}, {self.a2.pk}),
            ({"q": self.a1.service_order}, {self.a1.pk}),
            ({"criticidade": "severe"}, {self.a1.pk}),
        ]
        for params, expected in cases:
            with self.subTest(params=params):
                self.assertEqual(
                    self.ids(
                        self.monitoring(
                            {**params, "status": [self.parts.pk, self.service.pk]}
                        )
                    ),
                    expected,
                )
        empty = self.monitoring({"regiao": self.south.pk, "status": self.parts.pk})
        self.assertEqual(empty.context["filtered_plate_count"], 0)
        self.assertIn(
            {"value": str(self.parts.pk), "label": "PEÇAS", "selected": True},
            empty.context["status_filter_options"],
        )

    def test_status_options_and_unknown_selections_do_not_reveal_other_portfolios(self):
        self.client.force_login(self.owner)
        response = self.monitoring()
        self.assertNotContains(response, "APROVAÇÃO PRIVADA")
        self.assertEqual(
            {option["label"] for option in response.context["status_filter_options"]},
            {"PEÇAS", "EM SERVIÇO"},
        )
        selected = self.monitoring({"status": self.private.pk})
        self.assertEqual(self.ids(selected), set())
        self.assertNotContains(selected, "APROVAÇÃO PRIVADA")
        self.assertContains(selected, "Status indisponível")
        exported = self.client.get(
            reverse("vehicles:export_csv"), {"status": self.private.pk}
        )
        self.assertEqual(
            list(csv.DictReader(StringIO(exported.content.decode("utf-8-sig")))), []
        )

    def test_absent_closed_and_deleted_rows_do_not_supply_default_options(self):
        hidden = Status.objects.create(name="STATUS FORA DA BASE", stage=self.stage)
        for index, changes in enumerate(
            (
                {"bi_present": False},
                {"closed_at": timezone.now()},
                {"is_deleted": True},
            )
        ):
            episode = self.episode(f"HID{index:04d}", self.supplier_a)
            Episode.all_objects.filter(pk=episode.pk).update(status=hidden, **changes)
        response = self.monitoring()
        self.assertNotContains(response, "STATUS FORA DA BASE")
        history = self.monitoring({"finalizada": "1", "status": hidden.pk})
        self.assertEqual(history.context["page"].paginator.count, 2)
        self.assertContains(history, "STATUS FORA DA BASE")

    def test_invalid_ids_never_widen_the_result_and_untrusted_text_is_escaped(self):
        for value in ("invalid", "0", "-1", str(2**63), "<script>alert(1)</script>"):
            with self.subTest(value=value):
                response = self.monitoring({"status": value})
                self.assertEqual(self.ids(response), set())
                self.assertNotContains(response, "<script>alert(1)</script>")
        selected = self.monitoring({"status": ["invalid", self.parts.pk]})
        self.assertEqual(self.ids(selected), {self.a1.pk})
        self.parts.name = '<img src=x onerror="alert(1)">'
        self.parts.save()
        response = self.monitoring({"status": self.parts.pk})
        self.assertContains(response, "&lt;img")
        self.assertNotContains(response, self.parts.name)

    def test_all_pages_and_csv_use_the_same_filter_and_links_preserve_it(self):
        for index in range(26):
            episode = self.episode(f"EXT{index:04d}", self.supplier_a)
            episode.status = self.parts
            episode.save()
        params = {"status": str(self.parts.pk), "ordem": "fornecedor_az"}
        first, second = self.monitoring(params), self.monitoring({**params, "page": 2})
        self.assertEqual(first.context["page"].paginator.count, 27)
        self.assertEqual(first.context["filtered_plate_count"], 27)
        self.assertEqual(len(first.context["page"]), 25)
        self.assertEqual(len(second.context["page"]), 2)
        self.assertIn(
            "EM SERVIÇO",
            {option["label"] for option in first.context["status_filter_options"]},
        )
        expected = [
            episode.vehicle.plate
            for response in (first, second)
            for episode in response.context["page"]
        ]
        exported = self.client.get(reverse("vehicles:export_csv"), params)
        self.assertEqual(
            [
                row["Placa"]
                for row in csv.DictReader(
                    StringIO(exported.content.decode("utf-8-sig"))
                )
            ],
            expected,
        )
        links = fixtures.LinkCollector(first.content.decode()).links
        next_link = next(link for link in links if "page=2" in link)
        self.assertEqual(
            parse_qs(urlsplit(next_link).query)["status"], [str(self.parts.pk)]
        )
        history = next(
            link
            for link in links
            if "/acompanhamento/" in link and "return_to=" in link
        )
        origin = parse_qs(urlsplit(history).query)["return_to"][0]
        self.assertEqual(
            parse_qs(urlsplit(origin).query)["status"], [str(self.parts.pk)]
        )

    def test_status_form_and_clear_links_preserve_other_filters_but_reset_page(self):
        params = {
            "q": self.a1.vehicle.plate,
            "regiao": [self.north.pk, self.south.pk],
            "tecnico": fixtures.TECHNICIAN,
            "fornecedor": self.supplier_a.tax_id,
            "segmento": "GF",
            "criticidade": "severe",
            "ordem": "fornecedor_za",
            "finalizada": "1",
            "status": self.parts.pk,
            "page": 4,
        }
        response = self.monitoring(params)
        preserved = response.context["status_form_parameters"]
        self.assertNotIn("status", [name for name, _ in preserved])
        self.assertNotIn("page", [name for name, _ in preserved])
        cleared = parse_qs(urlsplit(response.context["clear_status_filter_url"]).query)
        self.assertNotIn("status", cleared)
        self.assertNotIn("page", cleared)
        self.assertEqual(cleared["regiao"], [str(self.north.pk), str(self.south.pk)])
        self.assertEqual(cleared["criticidade"], ["severe"])
        self.assertEqual(cleared["ordem"], ["fornecedor_za"])
        self.assertEqual(
            parse_qs(urlsplit(response.context["clear_criticality_url"]).query)[
                "status"
            ],
            [str(self.parts.pk)],
        )
        self.assertContains(
            response,
            f'<input type="hidden" name="status" value="{self.parts.pk}">',
            html=True,
        )

    def test_shared_delivery_table_filters_only_confirmed_rows_before_plate_deduplication(
        self,
    ):
        for episode in (self.a1, self.a2, self.b):
            confirm_delivery(
                episode=episode, user=self.admin, comment="Entrega sintética"
            )
        second = Episode.objects.create(
            vehicle=self.a1.vehicle,
            service_order="SS-SEGUNDA",
            region=self.north,
            supplier=self.supplier_a,
            stage=self.stage,
            status=self.service,
            entry_at=timezone.now(),
            created_by=self.admin,
        )
        confirm_delivery(episode=second, user=self.admin, comment="Outra SS sintética")
        response = self.client.get(
            reverse("vehicles:deliveries"), {"status": self.parts.pk}
        )
        self.assertEqual(self.ids(response), {self.a1.pk})
        self.assertEqual(response.context["delivery_counts"]["total"], 1)
        service = self.client.get(
            reverse("vehicles:deliveries"), {"status": self.service.pk}
        )
        self.assertEqual(self.ids(service), {self.a2.pk, second.pk})
        self.assertEqual(service.context["delivery_counts"]["total"], 2)
        self.assertIn("status=", service.context["operation_query"])
        self.assertEqual(
            urlsplit(service.context["clear_status_filter_url"]).path,
            reverse("vehicles:deliveries"),
        )
