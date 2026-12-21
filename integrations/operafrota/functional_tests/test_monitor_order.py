import csv
from io import StringIO
from urllib.parse import parse_qs, urlsplit

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import test_technician_filters as fixtures


class MonitoringOrderTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode

    def setUp(self):
        fixtures.TechnicianFilterTests.setUp(self)
        self.alvaro_supplier = self.supplier(
            "6", "Álvaro Auto Center", source="zeca Alves"
        )
        self.alvaro_supplier.legal_name = "ZZZ Razão Social"
        self.alvaro_supplier.save()
        self.alvaro = self.episode("ALV1A11", self.alvaro_supplier)
        self.alvaro.bi_idle_days = 1
        self.alvaro.save()
        bruno = self.supplier("7", "bravo Auto", source="bruno Melo")
        self.episode("BRU1A11", bruno)
        erica = self.supplier("8", "Érica Veículos", source="Érica Souza")
        self.episode("ERI1A11", erica)
        zeca = self.supplier("9", "zeca Auto", source="Álvaro Ribeiro")
        self.zeca = self.episode("ZEC1A11", zeca)
        self.zeca.bi_idle_days = 999
        self.zeca.save()

    def monitoring(self, **params):
        response = self.client.get(reverse("vehicles:list"), params)
        self.assertEqual(response.status_code, 200)
        return response

    def test_az_and_za_use_displayed_suppliers_not_owner_or_legal_names(self):
        expected = [
            "Álvaro Auto Center",
            "bravo Auto",
            "Érica Veículos",
            "Oficina Ágata Centro",
            "Oficina Ágata Sul",
            "Oficina Beto",
            "Oficina da Rede",
            "Oficina Equipe",
            "zeca Auto",
        ]
        for order, names in (
            ("fornecedor_az", expected),
            ("fornecedor_za", list(reversed(expected))),
        ):
            with self.subTest(order=order):
                response = self.monitoring(ordem=order)
                self.assertEqual(
                    [
                        str(episode.supplier) if episode.supplier else "-"
                        for episode in response.context["page"]
                    ],
                    names + ["-"],
                )
                self.assertEqual(response.context["selected_order"], order)

    def test_previous_sort_links_use_the_corrected_supplier_order(self):
        for old, new in (
            ("responsavel_az", "fornecedor_az"),
            ("responsavel_za", "fornecedor_za"),
        ):
            with self.subTest(old=old):
                previous = self.monitoring(ordem=old)
                current = self.monitoring(ordem=new)
                self.assertEqual(previous.context["selected_order"], new)
                self.assertEqual(
                    [episode.pk for episode in previous.context["page"]],
                    [episode.pk for episode in current.context["page"]],
                )

    def test_sort_is_global_before_pagination_stable_and_shared_with_csv(self):
        for index in range(26):
            episode = self.episode("AZA" + str(index).zfill(4), self.alvaro_supplier)
            episode.bi_idle_days = 1
            episode.save()
        params = {"ordem": "fornecedor_az"}
        first = self.monitoring(**params)
        second = self.monitoring(**params, page=2)
        self.assertEqual(first.context["page"].paginator.count, 36)
        self.assertEqual(
            {str(episode.supplier) for episode in first.context["page"]},
            {"Álvaro Auto Center"},
        )
        self.assertEqual(
            [str(episode.supplier) for episode in second.context["page"]][:2],
            ["Álvaro Auto Center", "Álvaro Auto Center"],
        )
        expected = [
            episode.vehicle.plate
            for response in (first, second)
            for episode in response.context["page"]
        ]
        self.assertEqual(len(set(expected)), 36)
        again = self.monitoring(**params)
        self.assertEqual(
            [episode.vehicle.plate for episode in again.context["page"]], expected[:25]
        )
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
            parse_qs(urlsplit(next_link).query)["ordem"], ["fornecedor_az"]
        )

    def test_default_and_unknown_order_preserve_bi_priority(self):
        for value in ("", "invalid", "-supplier__owner__password"):
            with self.subTest(value=value):
                response = self.monitoring(ordem=value)
                self.assertEqual(response.context["page"][0].pk, self.zeca.pk)
                self.assertEqual(response.context["selected_order"], "")
        empty = self.monitoring(ordem="fornecedor_az", q="SEM-RESULTADO")
        self.assertEqual(empty.context["page"].paginator.count, 0)

    def test_all_filter_values_and_the_selected_order_are_preserved(self):
        params = {
            "ordem": "fornecedor_za",
            "q": self.a1.vehicle.plate,
            "regiao": str(self.north.pk),
            "tecnico": fixtures.TECHNICIAN,
            "fornecedor": self.supplier_a.tax_id,
            "segmento": "GF",
        }
        response = self.monitoring(**params)
        self.assertEqual(
            [episode.pk for episode in response.context["page"]], [self.a1.pk]
        )
        self.assertEqual(response.context["filtered_plate_count"], 1)
        self.assertContains(response, 'name="ordem" form="monitor-filters"')
        links = fixtures.LinkCollector(response.content.decode()).links
        exported = next(link for link in links if "exportar.csv?" in link)
        self.assertEqual(
            parse_qs(urlsplit(exported).query),
            {key: [value] for key, value in params.items()},
        )

    def test_sort_does_not_expand_the_authorized_or_current_portfolio(self):
        self.client.force_login(self.owner)
        response = self.monitoring(ordem="fornecedor_az")
        self.assertEqual(
            [episode.pk for episode in response.context["page"]],
            [self.a1.pk, self.a2.pk, self.legacy.pk],
        )
        self.assertNotContains(response, "Álvaro Auto Center")
        self.a1.bi_present = False
        self.a1.save()
        self.a2.closed_at = timezone.now()
        self.a2.save()
        current = self.monitoring(ordem="fornecedor_za")
        self.assertEqual(
            [episode.pk for episode in current.context["page"]], [self.legacy.pk]
        )
