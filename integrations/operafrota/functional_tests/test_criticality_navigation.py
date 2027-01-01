import csv
from html.parser import HTMLParser
from io import StringIO
from urllib.parse import parse_qs, urlsplit

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from tracking.models import Episode
from . import test_technician_filters as fixtures


class RiskLinks(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.links = {}
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and "data-criticality" in attrs:
            self.links[attrs["data-criticality"]] = attrs["href"]


class CriticalityNavigationTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode

    def setUp(self):
        fixtures.TechnicianFilterTests.setUp(self)
        for episode, days in (
            (self.a1, 19),
            (self.a2, 20),
            (self.b, 30),
            (self.legacy, 60),
            (self.unassigned, 0),
            (self.named, 59),
        ):
            episode.bi_idle_days = days
            episode.save(update_fields=["bi_idle_days"])
        self.subscription = self.episode("SUB1A11", self.supplier_a, segment="MEOO")
        self.subscription.bi_idle_days = 29
        self.subscription.save(update_fields=["bi_idle_days"])
        self.groups = {
            "low": {self.a1.pk, self.unassigned.pk},
            "medium": {self.a2.pk, self.subscription.pk},
            "high": {self.b.pk, self.named.pk},
            "severe": {self.legacy.pk},
        }
        self.all_ids = set().union(*self.groups.values())
        self.dashboard_keys = {
            "low": "baixa",
            "medium": "media",
            "high": "alta",
            "severe": "grave",
        }

    def dashboard(self, params=None):
        response = self.client.get(reverse("dashboard"), params or {})
        self.assertEqual(response.status_code, 200)
        return response

    def monitoring(self, params=None):
        response = self.client.get(reverse("vehicles:list"), params or {})
        self.assertEqual(response.status_code, 200)
        return response

    def row_ids(self, response):
        return {episode.pk for episode in response.context["page"].object_list}

    def assert_summary(self, response, total, rac, gf, subscription):
        self.assertEqual(response.context["filtered_plate_count"], total)
        self.assertEqual(
            response.context["filtered_segment_counts"],
            {"RAC": rac, "GF": gf, "ASSINATURA": subscription},
        )
        self.assertContains(response, "data-plate-summary")
        self.assertContains(response, f"data-plate-total>{total}</strong>")
        self.assertEqual(rac + gf + subscription, total)

    def test_each_card_opens_exactly_its_plates_with_every_filter_combination(self):
        cases = [
            ({}, self.all_ids),
            ({"regiao": self.north.pk}, self.all_ids - {self.a2.pk}),
            ({"regiao": self.south.pk}, {self.a2.pk}),
            (
                {"tecnico": fixtures.TECHNICIAN},
                {self.a1.pk, self.a2.pk, self.subscription.pk},
            ),
            (
                {"fornecedor": self.supplier_a.tax_id},
                {self.a1.pk, self.subscription.pk},
            ),
            (
                {"fornecedor": "Oficina Agata Centro"},
                {self.a1.pk, self.subscription.pk},
            ),
            ({"segmento": "RAC"}, {self.a2.pk}),
            ({"segmento": "ASSINATURA"}, {self.subscription.pk}),
            (
                {
                    "regiao": [self.north.pk, self.south.pk],
                    "segmento": ["RAC", "ASSINATURA"],
                },
                {self.a2.pk, self.subscription.pk},
            ),
            (
                {
                    "tecnico": fixtures.TECHNICIAN,
                    "regiao": self.north.pk,
                    "segmento": "GF",
                },
                {self.a1.pk},
            ),
            ({"fornecedor": "Fornecedor inexistente"}, set()),
        ]
        for params, allowed in cases:
            with self.subTest(params=params):
                response = self.dashboard(params)
                links = RiskLinks(response.content.decode()).links
                self.assertEqual(set(links), set(self.groups))
                self.assertEqual(response.context["total"], len(allowed))
                for level, members in self.groups.items():
                    expected = allowed & members
                    self.assertEqual(
                        response.context[self.dashboard_keys[level]], len(expected)
                    )
                    target = self.client.get(links[level])
                    self.assertEqual(target.status_code, 200)
                    self.assertEqual(self.row_ids(target), expected)
                    self.assertEqual(
                        target.context["filtered_plate_count"], len(expected)
                    )
                    self.assertEqual(target.context["selected_criticality"], level)

    def test_segment_summary_is_always_visible_with_no_filter_or_any_filter(self):
        cases = [
            ({}, (7, 1, 5, 1)),
            ({"regiao": self.north.pk}, (6, 0, 5, 1)),
            ({"regiao": self.south.pk}, (1, 1, 0, 0)),
            ({"tecnico": fixtures.TECHNICIAN}, (3, 1, 1, 1)),
            ({"fornecedor": self.supplier_a.tax_id}, (2, 0, 1, 1)),
            ({"segmento": "GF"}, (5, 0, 5, 0)),
            ({"segmento": "RAC"}, (1, 1, 0, 0)),
            ({"segmento": "ASSINATURA"}, (1, 0, 0, 1)),
            (
                {"regiao": [self.north.pk, self.south.pk], "segmento": ["GF", "RAC"]},
                (6, 1, 5, 0),
            ),
            ({"fornecedor": "Inexistente"}, (0, 0, 0, 0)),
        ]
        for params, expected in cases:
            with self.subTest(params=params):
                self.assert_summary(self.dashboard(params), *expected)
                self.assert_summary(self.monitoring(params), *expected)
        self.assert_summary(self.monitoring({"q": self.a1.service_order}), 1, 0, 1, 0)
        self.assert_summary(self.monitoring({"q": "SEM-RESULTADO"}), 0, 0, 0, 0)

    def test_card_links_preserve_multiple_operational_filters_and_drop_unrelated_fields(
        self,
    ):
        params = {
            "regiao": [str(self.north.pk), str(self.south.pk)],
            "tecnico": [fixtures.TECHNICIAN, fixtures.LEGACY],
            "fornecedor": [
                self.supplier_a.tax_id,
                self.supplier_a2.tax_id,
                self.supplier_legacy.tax_id,
            ],
            "segmento": ["GF", "RAC", "ASSINATURA"],
            "q": "IGNORADO-PELO-PAINEL",
            "tab": "visao",
            "nps_ano": "2027",
            "nps_mes": "1",
            "page": "9",
        }
        response = self.dashboard(params)
        for level, link in RiskLinks(response.content.decode()).links.items():
            query = parse_qs(urlsplit(link).query)
            self.assertEqual(urlsplit(link).path, reverse("vehicles:list"))
            self.assertEqual(query["regiao"], params["regiao"])
            self.assertEqual(query["tecnico"], params["tecnico"])
            self.assertEqual(query["fornecedor"], params["fornecedor"])
            self.assertEqual(query["segmento"], ["GF", "RAC", "MEOO"])
            self.assertEqual(query["criticidade"], [level])
            self.assertFalse({"q", "tab", "nps_ano", "nps_mes", "page"} & query.keys())
            self.assertEqual(
                self.client.get(link).context["filtered_plate_count"],
                response.context[self.dashboard_keys[level]],
            )

    def duplicate(self, episode, days, supplier=None):
        return Episode.objects.create(
            vehicle=episode.vehicle,
            service_order="OUTRA-SS-" + str(episode.pk),
            supplier=supplier or episode.supplier,
            region=episode.region,
            stage=self.stage,
            status=self.status,
            created_by=self.admin,
            entry_at=timezone.now(),
            bi_idle_days=days,
        )

    def test_highest_idle_time_is_exclusive_and_other_ss_do_not_duplicate_the_count(
        self,
    ):
        older = self.duplicate(self.a1, 80)
        dashboard = self.dashboard()
        self.assertEqual(
            (dashboard.context["baixa"], dashboard.context["grave"]), (1, 2)
        )
        low = self.monitoring({"criticidade": "low"})
        self.assertEqual(self.row_ids(low), {self.unassigned.pk})
        severe = self.monitoring({"criticidade": "severe"})
        self.assertEqual(self.row_ids(severe), {older.pk, self.legacy.pk})
        self.assert_summary(severe, 2, 0, 2, 0)
        all_rows = self.monitoring()
        self.assertEqual(all_rows.context["page"].paginator.count, 8)
        self.assert_summary(all_rows, 7, 1, 5, 1)
        self.assert_summary(dashboard, 7, 1, 5, 1)

    def test_hidden_ss_cannot_change_a_plate_criticality_in_the_visible_portfolio(self):
        hidden = self.duplicate(self.a1, 90, supplier=self.supplier_b)
        self.client.force_login(self.owner)
        response = self.dashboard()
        self.assert_summary(response, 4, 1, 2, 1)
        self.assertEqual(response.context["baixa"], 1)
        low_link = RiskLinks(response.content.decode()).links["low"]
        low = self.client.get(low_link)
        self.assertEqual(self.row_ids(low), {self.a1.pk})
        self.assertNotIn(hidden.pk, self.row_ids(low))
        self.assert_summary(
            self.monitoring({"fornecedor": self.supplier_b.tax_id}), 0, 0, 0, 0
        )
        self.client.force_login(self.admin)
        filtered = self.dashboard({"tecnico": fixtures.TECHNICIAN})
        self.assertEqual(filtered.context["baixa"], 1)
        self.assertEqual(
            self.row_ids(
                self.client.get(RiskLinks(filtered.content.decode()).links["low"])
            ),
            {self.a1.pk},
        )

    def test_idle_time_boundaries_use_imported_days_and_not_stored_severity_or_deadline(
        self,
    ):
        for days, expected in (
            (0, "low"),
            (19, "low"),
            (20, "medium"),
            (29, "medium"),
            (30, "high"),
            (59, "high"),
            (60, "severe"),
            (180, "severe"),
        ):
            with self.subTest(days=days):
                self.a1.bi_idle_days = days
                self.a1.severity = "low"
                self.a1.expected_at = timezone.now() - timezone.timedelta(days=2)
                self.a1.save()
                for level in self.groups:
                    rows = self.row_ids(self.monitoring({"criticidade": level}))
                    self.assertEqual(self.a1.pk in rows, level == expected)

    def test_closed_absent_and_soft_deleted_rows_do_not_enter_active_cards_or_summary(
        self,
    ):
        for number, change in enumerate(
            ("closed", "absent", "deleted", "vehicle_deleted"), 1
        ):
            episode = self.episode(f"DEL{number:04d}", self.supplier_a)
            episode.bi_idle_days = 90
            if change == "closed":
                episode.closed_at = timezone.now()
            elif change == "absent":
                episode.bi_present = False
            elif change == "deleted":
                episode.is_deleted = True
            else:
                episode.vehicle.is_deleted = True
                episode.vehicle.save(update_fields=["is_deleted"])
            episode.save()
        dashboard = self.dashboard()
        self.assert_summary(dashboard, 7, 1, 5, 1)
        self.assert_summary(self.monitoring(), 7, 1, 5, 1)
        severe = self.client.get(RiskLinks(dashboard.content.decode()).links["severe"])
        self.assertEqual(self.row_ids(severe), {self.legacy.pk})

    def test_counter_and_csv_cover_all_pages_preserving_the_criticality(self):
        for number in range(30):
            episode = self.episode(f"GRV{number:04d}", self.supplier_a)
            episode.bi_idle_days = 90
            episode.save(update_fields=["bi_idle_days"])
        self.duplicate(self.legacy, 70)
        params = {"criticidade": "severe", "ordem": "fornecedor_az"}
        response = self.monitoring(params)
        self.assert_summary(response, 31, 0, 31, 0)
        self.assertEqual(len(response.context["page"].object_list), 25)
        links = fixtures.LinkCollector(response.content.decode()).links
        next_page = next(
            link for link in links if link.startswith("?") and "page=2" in link
        )
        self.assertEqual(parse_qs(urlsplit(next_page).query)["criticidade"], ["severe"])
        second = self.client.get(reverse("vehicles:list") + next_page)
        self.assert_summary(second, 31, 0, 31, 0)
        self.assertContains(second, 'name="criticidade" value="severe"')
        exported = self.client.get(reverse("vehicles:export_csv"), params)
        rows = list(csv.DictReader(StringIO(exported.content.decode("utf-8-sig"))))
        self.assertEqual(len({row["Placa"] for row in rows}), 31)
        self.assertEqual({row["Criticidade"] for row in rows}, {"severe"})

    def test_removing_criticality_keeps_other_filters_search_order_and_history_scope(
        self,
    ):
        params = {
            "criticidade": "medium",
            "regiao": self.north.pk,
            "tecnico": fixtures.TECHNICIAN,
            "q": "SS-",
            "ordem": "fornecedor_az",
            "finalizada": "1",
            "page": "3",
        }
        response = self.monitoring(params)
        query = parse_qs(urlsplit(response.context["clear_criticality_url"]).query)
        self.assertNotIn("criticidade", query)
        self.assertNotIn("page", query)
        for key in ("regiao", "tecnico", "q", "ordem", "finalizada"):
            self.assertEqual(query[key], [str(params[key])])
        self.assertContains(response, 'name="criticidade" value="medium"')
        self.assertContains(response, "Criticidade: Média")

    def test_invalid_band_and_foreign_portfolio_return_visible_zero_counts(self):
        self.assert_summary(self.monitoring({"criticidade": "unknown"}), 0, 0, 0, 0)
        self.client.force_login(self.owner)
        self.assert_summary(
            self.monitoring(
                {"criticidade": "high", "fornecedor": self.supplier_b.tax_id}
            ),
            0,
            0,
            0,
            0,
        )
        self.owner.user_permissions.clear()
        self.assertEqual(
            self.client.get(
                reverse("vehicles:list"), {"criticidade": "severe"}
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 403)
