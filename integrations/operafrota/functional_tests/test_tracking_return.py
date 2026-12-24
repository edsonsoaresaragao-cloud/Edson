from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from django.test import RequestFactory, TestCase
from django.urls import get_script_prefix, reverse, set_script_prefix
from django.utils import timezone

from tracking.models import Update
from tracking.navigation import episode_navigation
from . import test_technician_filters as fixtures
from .test_technician_filters import LinkCollector


class TrackingReturnTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode

    def setUp(self):
        fixtures.TechnicianFilterTests.setUp(self)

    def source(self, **changes):
        values = {
            "q": "",
            "regiao": str(self.north.pk),
            "tecnico": fixtures.TECHNICIAN,
            "fornecedor": self.supplier_a.tax_id,
            "segmento": "GF",
            "ordem": "fornecedor_az",
            "page": "2",
        }
        return reverse("vehicles:list") + "?" + urlencode({**values, **changes})

    def detail(self, episode=None, **query):
        response = self.client.get(
            reverse("tracking:detail", args=[(episode or self.a1).pk]), query
        )
        self.assertEqual(response.status_code, 200)
        return response

    def save(self, source=None, episode=None, comment="Atualização de teste"):
        episode = episode or self.a1
        values = {
            "comment": comment,
            "status": self.status.pk,
            "next_action_at": (timezone.localtime() + timedelta(days=1)).strftime(
                "%Y-%m-%dT%H:%M"
            ),
        }
        if source is not None:
            values["return_to"] = source
        return self.client.post(
            reverse("tracking:quick_update", args=[episode.pk]), values
        )

    def test_monitoring_link_preserves_all_filters_sort_and_actual_second_page(self):
        for index in range(26):
            self.episode(f"RET{index:04d}", self.supplier_a)
        response = self.client.get(self.source())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page"].number, 2)
        episode = response.context["page"][0]
        detail_path = reverse("tracking:detail", args=[episode.pk])
        link = next(
            link
            for link in LinkCollector(response.content.decode()).links
            if urlsplit(link).path == detail_path
        )
        self.assertEqual(
            parse_qs(urlsplit(link).query)["return_to"],
            [response.wsgi_request.get_full_path()],
        )

    def test_save_shows_new_history_and_returns_to_the_original_filtered_list(self):
        source = self.source()
        detail = self.detail(return_to=source)
        form = self.client.get(detail.context["episode_update_url"])
        self.assertEqual(form.context["return_to"], source)
        response = self.save(source, comment="Novo histórico para conferir")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            parse_qs(urlsplit(response["Location"]).query)["return_to"], [source]
        )
        updated = self.client.get(response["Location"])
        self.assertEqual(
            updated.context["updates"][0].comment, "Novo histórico para conferir"
        )
        self.assertIn(source, LinkCollector(updated.content.decode()).links)
        self.a1.refresh_from_db()
        self.assertIsNotNone(self.a1.last_update_at)
        self.assertIsNotNone(self.a1.next_action_at)

    def test_validation_error_keeps_origin_and_cancel_returns_to_history(self):
        source = self.source(q="SS-ABC1D23")
        response = self.client.post(
            reverse("tracking:quick_update", args=[self.a1.pk]),
            {"return_to": source, "comment": ""},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("comment", response.context["form"].errors)
        self.assertEqual(response.context["return_to"], source)
        back = response.context["episode_detail_url"]
        self.assertEqual(
            urlsplit(back).path, reverse("tracking:detail", args=[self.a1.pk])
        )
        self.assertEqual(parse_qs(urlsplit(back).query)["return_to"], [source])
        self.assertFalse(Update.objects.exists())

    def test_history_order_preserves_origin_and_newest_id_breaks_timestamp_ties(self):
        source = self.source()
        tie = timezone.now()
        first = Update.objects.create(
            episode=self.a1, author=self.admin, comment="Primeiro"
        )
        second = Update.objects.create(
            episode=self.a1, author=self.admin, comment="Segundo"
        )
        Update.objects.filter(pk__in=[first.pk, second.pk]).update(created_at=tie)
        detail = self.detail(return_to=source, ordem="asc")
        self.assertEqual(list(detail.context["updates"]), [first, second])
        order_link = next(
            link
            for link in LinkCollector(detail.content.decode()).links
            if link.startswith("?ordem=")
        )
        self.assertEqual(parse_qs(urlsplit(order_link).query)["return_to"], [source])
        with patch("django.utils.timezone.now", return_value=tie):
            saved = self.save(source, comment="Nova atualização empatada")
        updated = self.client.get(saved["Location"])
        self.assertEqual(updated.context["order"], "desc")
        self.assertEqual(
            updated.context["updates"][0].comment, "Nova atualização empatada"
        )

    def test_legacy_entry_uses_only_known_same_origin_referers(self):
        sources = [
            self.source(),
            reverse("vehicles:deliveries") + "?segmento=GF",
            reverse("suppliers:detail", args=[self.supplier_a.pk]),
        ]
        path = reverse("tracking:detail", args=[self.a1.pk])
        for source in sources:
            with self.subTest(source=source):
                response = self.client.get(
                    path, HTTP_REFERER="http://testserver" + source
                )
                self.assertEqual(response.context["return_to"], source)
        external = self.client.get(
            path, HTTP_REFERER="https://outside.invalid" + self.source()
        )
        self.assertEqual(external.context["return_to"], reverse("vehicles:list"))

    def test_external_malformed_and_looping_return_targets_use_the_monitoring_fallback(
        self,
    ):
        targets = [
            "https://outside.invalid/veiculos/",
            "//outside.invalid/veiculos/",
            "/\\outside.invalid/veiculos/",
            "javascript:alert(1)",
            "/veiculos/\r\nLocation: https://outside.invalid",
            "/admin/",
            "/veiculos/../acesso/sair/",
            reverse("tracking:detail", args=[self.a1.pk]),
            reverse("tracking:quick_update", args=[self.a1.pk]),
        ]
        for target in targets:
            with self.subTest(target=target):
                response = self.detail(return_to=target)
                self.assertEqual(
                    response.context["return_to"], reverse("vehicles:list")
                )
        saved = self.save("https://outside.invalid/")
        self.assertEqual(
            saved["Location"], reverse("tracking:detail", args=[self.a1.pk])
        )

    def test_direct_entry_and_post_keep_the_existing_canonical_detail_url(self):
        response = self.detail()
        self.assertEqual(response.context["return_to"], reverse("vehicles:list"))
        self.assertNotContains(response, "data-history-back")
        form = self.client.get(reverse("tracking:quick_update", args=[self.a1.pk]))
        self.assertEqual(
            form.context["episode_detail_url"],
            reverse("tracking:detail", args=[self.a1.pk]),
        )
        self.assertNotContains(form, "data-history-back")
        saved = self.save()
        self.assertEqual(
            saved["Location"], reverse("tracking:detail", args=[self.a1.pk])
        )

    def test_return_links_honor_operafrota_prefix_and_reject_paths_outside_it(self):
        previous = get_script_prefix()
        try:
            set_script_prefix("/operafrota/")
            source = self.source()
            request = RequestFactory().get("/", {"return_to": source})
            navigation = episode_navigation(request, self.a1)
            self.assertEqual(navigation["return_to"], source)
            self.assertTrue(navigation["episode_detail_url"].startswith("/operafrota/"))
            request = RequestFactory().get("/", {"return_to": "/veiculos/?q=ABC"})
            self.assertEqual(
                episode_navigation(request, self.a1)["return_to"],
                "/operafrota/veiculos/",
            )
        finally:
            set_script_prefix(previous)

    def test_two_open_origins_do_not_overwrite_each_other(self):
        first_source = self.source()
        second_source = reverse("vehicles:deliveries") + "?segmento=RAC&page=3"
        self.detail(self.a1, return_to=first_source)
        self.detail(self.b, return_to=second_source)
        saved = self.save(first_source)
        first_detail = self.client.get(saved["Location"])
        second_detail = self.detail(self.b, return_to=second_source)
        self.assertEqual(first_detail.context["return_to"], first_source)
        self.assertEqual(second_detail.context["return_to"], second_source)
