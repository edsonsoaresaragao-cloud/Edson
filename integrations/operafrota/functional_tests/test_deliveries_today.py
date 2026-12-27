from datetime import datetime, time, timedelta, timezone as dt_timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from corporate_access.models import CorporateIdentity
from tracking.models import Episode
from tracking.deliveries import confirm_delivery
from . import test_technician_filters as fixtures


class DeliveriesTodayTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode

    def setUp(self):
        self.enterContext(timezone.override("America/Sao_Paulo"))
        # UTC has already moved to tomorrow, but the operational day is still Dec 21.
        self.now = datetime(2026, 12, 22, 2, 30, tzinfo=dt_timezone.utc)
        self.enterContext(patch("django.utils.timezone.now", return_value=self.now))
        fixtures.TechnicianFilterTests.setUp(self)
        self.today = timezone.localdate()
        self.start = timezone.make_aware(datetime.combine(self.today, time.min))
        self.due(self.a1, hour=14)
        self.due(self.a2, hour=9)
        self.due(self.b, hour=18)
        self.due(self.legacy, hour=20)
        self.due(self.named, hour=10, day=1)
        self.subscription = self.episode("ASG1A11", self.supplier_a, segment="MEOO")
        self.due(self.subscription, hour=17)

    def due(self, episode, hour=12, day=0):
        episode.expected_at = self.start + timedelta(days=day, hours=hour)
        episode.save()
        self.confirmed(episode, episode.expected_at)
        return episode

    def confirmed(self, episode, at):
        with patch("django.utils.timezone.now", return_value=at):
            confirm_delivery(episode=episode, user=self.admin, comment="Entrega sintética confirmada.")

    def deliveries(self, **params):
        response = self.client.get(reverse("vehicles:deliveries"), params)
        self.assertEqual(response.status_code, 200)
        return response

    def plates(self, response):
        return {episode.vehicle.plate for episode in response.context["page"]}

    def test_unfiltered_cards_list_confirmed_segments_and_order_by_confirmation(self):
        response = self.deliveries()
        self.assertEqual(response.context["delivery_date"], self.today)
        self.assertEqual(
            response.context["delivery_counts"],
            {"total": 5, "rac": 1, "gf": 3, "subscription": 1},
        )
        self.assertEqual(
            [episode.vehicle.plate for episode in response.context["page"]],
            ["JKL4M89", "GHI3J67", "ASG1A11", "ABC1D23", "DEF2G45"],
        )
        for key in ("total", "RAC", "GF", "ASSINATURA"):
            self.assertContains(response, f'data-delivery-count="{key}"', count=1)
        self.assertContains(response, "21/12/2026")

    def test_local_midnight_boundaries_use_confirmation_and_not_next_action(self):
        for plate, expected in (
            ("BEF1A11", self.start - timedelta(microseconds=1)),
            ("STA1A11", self.start),
            ("END1A11", self.start + timedelta(days=1, microseconds=-1)),
            ("NXT1A11", self.start + timedelta(days=1)),
        ):
            episode = self.episode(plate, self.supplier_a)
            self.confirmed(episode, expected)
        self.unassigned.next_action_at = self.start + timedelta(hours=10)
        self.unassigned.save()
        self.named.next_action_at = self.start + timedelta(hours=11)
        self.named.save()
        self.a1.next_action_at = self.start + timedelta(days=1, hours=21)
        self.a1.save()
        with patch("django.utils.timezone.now", return_value=self.start + timedelta(days=1, microseconds=-1)):
            response = self.deliveries(data="2027-01-01")
        self.assertTrue({"STA1A11", "END1A11", "ABC1D23"} <= self.plates(response))
        self.assertFalse(
            {"BEF1A11", "NXT1A11", "MNO5P01", "QRS6T23"} & self.plates(response)
        )
        single = self.deliveries(q="ABC1D23")
        self.assertContains(single, ">14:00</time>")
        self.assertNotContains(single, ">21:00</time>")

    def test_filters_follow_region_technician_supplier_and_segment_inheritance(self):
        cases = [
            (
                {"regiao": str(self.north.pk)},
                {"total": 4, "rac": 0, "gf": 3, "subscription": 1},
            ),
            (
                {"tecnico": fixtures.TECHNICIAN},
                {"total": 3, "rac": 1, "gf": 1, "subscription": 1},
            ),
            (
                {"fornecedor": self.supplier_a.tax_id},
                {"total": 2, "rac": 0, "gf": 1, "subscription": 1},
            ),
            (
                {"segmento": "ASSINATURA"},
                {"total": 1, "rac": 0, "gf": 0, "subscription": 1},
            ),
        ]
        for params, expected in cases:
            with self.subTest(params=params):
                self.assertEqual(
                    self.deliveries(**params).context["delivery_counts"], expected
                )
        params = {
            "q": "ABC1D23",
            "regiao": str(self.north.pk),
            "tecnico": fixtures.TECHNICIAN,
            "fornecedor": self.supplier_a.tax_id,
            "segmento": "GF",
        }
        response = self.deliveries(**params)
        self.assertEqual(self.plates(response), {"ABC1D23"})
        self.assertEqual(response.context["delivery_counts"]["total"], 1)
        options = response.context["filter_data"]["fields"]
        self.assertNotIn(
            self.supplier_username.tax_id,
            {item["value"] for item in options["fornecedor"]},
        )
        self.assertEqual(
            {item["value"]: item["text"] for item in response.context["segments"]},
            {"GF": "GF", "MEOO": "ASSINATURA", "RAC": "RAC"},
        )
        subscription = self.deliveries(segmento="ASSINATURA")
        self.assertEqual(
            [item["value"] for item in subscription.context["regions"]],
            [str(self.north.pk)],
        )
        self.assertEqual(subscription.context["technicians"], [fixtures.TECHNICIAN])

    def test_confirmed_closed_and_absent_records_remain_counted_but_deleted_are_hidden(
        self,
    ):
        self.a1.is_deleted = True
        self.a1.save()
        self.a2.vehicle.is_deleted = True
        self.a2.vehicle.save()
        self.b.closed_at = self.now
        self.b.save()
        self.legacy.bi_present = False
        self.legacy.save()
        response = self.deliveries(finalizada="1")
        self.assertEqual(self.plates(response), {"ASG1A11", "GHI3J67", "JKL4M89"})
        self.assertEqual(response.context["delivery_counts"]["total"], 3)
        self.assertNotContains(response, 'type="hidden" name="finalizada"')

    def test_same_plate_counts_once_using_latest_matching_confirmation_in_its_portfolio(
        self,
    ):
        other_order = Episode.objects.create(
            vehicle=self.a1.vehicle,
            service_order="SS-OUTRA",
            region=self.north,
            supplier=self.supplier_b,
            stage=self.stage,
            status=self.status,
            entry_at=self.a1.entry_at,
            expected_at=self.start + timedelta(hours=12),
            created_by=self.admin,
        )
        self.confirmed(other_order, self.start + timedelta(hours=16))
        response = self.deliveries(q="ABC1D23")
        self.assertEqual(
            [episode.pk for episode in response.context["page"]], [other_order.pk]
        )
        self.assertEqual(response.context["delivery_counts"]["total"], 1)
        own_supplier = self.deliveries(q="ABC1D23", fornecedor=self.supplier_a.tax_id)
        self.assertEqual(
            [episode.pk for episode in own_supplier.context["page"]], [self.a1.pk]
        )
        self.client.force_login(self.owner)
        own_portfolio = self.deliveries(q="ABC1D23")
        self.assertEqual(
            [episode.pk for episode in own_portfolio.context["page"]], [self.a1.pk]
        )

    def test_cards_cover_all_pages_and_links_preserve_every_filter(self):
        for index in range(28):
            self.due(self.episode(f"PAG{index:04d}", self.supplier_a), hour=8)
        params = {
            "q": "PAG",
            "regiao": str(self.north.pk),
            "tecnico": fixtures.TECHNICIAN,
            "fornecedor": self.supplier_a.tax_id,
            "segmento": "GF",
            "ordem": "fornecedor_za",
        }
        first = self.deliveries(**params)
        second = self.deliveries(**params, page=2)
        for response in (first, second):
            self.assertEqual(
                response.context["delivery_counts"],
                {"total": 28, "rac": 0, "gf": 28, "subscription": 0},
            )
            self.assertEqual(response.context["page"].paginator.count, 28)
        self.assertEqual(len(first.context["page"]), 25)
        self.assertEqual(len(second.context["page"]), 3)
        self.assertFalse(self.plates(first) & self.plates(second))
        links = fixtures.LinkCollector(first.content.decode()).links
        following = next(link for link in links if "page=2" in link)
        self.assertEqual(
            parse_qs(urlsplit(following).query),
            {**{key: [value] for key, value in params.items()}, "page": ["2"]},
        )
        self.assertIn(reverse("vehicles:deliveries"), links)

    def test_access_is_authorized_and_counts_never_include_other_portfolios(self):
        self.client.force_login(self.owner)
        response = self.deliveries()
        self.assertEqual(
            self.plates(response), {"ABC1D23", "DEF2G45", "JKL4M89", "ASG1A11"}
        )
        self.assertEqual(
            response.context["delivery_counts"],
            {"total": 4, "rac": 1, "gf": 2, "subscription": 1},
        )
        self.assertNotContains(response, "Oficina Beto")
        user = get_user_model().objects.create_user(
            "no_delivery_access", email="none.fixture@localiza.com"
        )
        CorporateIdentity.objects.create(
            user=user, email=user.email, verified_at=self.now
        )
        self.client.force_login(user)
        self.assertEqual(
            self.client.get(reverse("vehicles:deliveries")).status_code, 403
        )
        self.client.logout()
        self.assertEqual(
            self.client.get(reverse("vehicles:deliveries")).status_code, 302
        )

    def test_empty_results_keep_zero_cards_and_clear_stays_on_deliveries(self):
        response = self.deliveries(q="NENHUMA-PLACA", page=99)
        self.assertEqual(
            response.context["delivery_counts"],
            {"total": 0, "rac": 0, "gf": 0, "subscription": 0},
        )
        self.assertContains(
            response,
            "Nenhuma entrega confirmada hoje nos filtros selecionados.",
        )
        self.assertContains(
            response, f'href="{reverse("vehicles:deliveries")}">Limpar</a>'
        )

    def test_button_exists_only_in_monitoring_header_and_carries_filters_without_page(
        self,
    ):
        params = {
            "tecnico": fixtures.TECHNICIAN,
            "segmento": "RAC",
            "page": "2",
            "finalizada": "1",
        }
        response = self.client.get(reverse("vehicles:list"), params)
        html = response.content.decode()
        self.assertEqual(html.count(">Entregas do dia</a>"), 1)
        self.assertLess(
            html.index(">Entregas do dia</a>"), html.index(">Placas por fornecedor</a>")
        )
        links = fixtures.LinkCollector(html).links
        delivery_link = next(
            link for link in links if reverse("vehicles:deliveries") in link
        )
        self.assertEqual(
            parse_qs(urlsplit(delivery_link).query),
            {"tecnico": [fixtures.TECHNICIAN], "segmento": ["RAC"]},
        )
        navigation = html.split('aria-label="Navegação principal"', 1)[1].split(
            "</nav>", 1
        )[0]
        self.assertNotIn(reverse("vehicles:deliveries"), navigation)
        dashboard = self.client.get(reverse("dashboard"))
        self.assertNotContains(dashboard, reverse("vehicles:deliveries"))
