"""Browser checks use only synthetic accounts, workbooks and delivery records."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db import connections
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook
from playwright.sync_api import expect, sync_playwright

from corporate_access.models import CorporateIdentity
from imports_app.models import ImportJob
from imports_app.services import confirm
from tracking.models import DeliveryConfirmation, Episode, Stage, Status


class DeliveryBrowserTests(StaticLiveServerTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            "delivery_browser_fixture", "delivery.browser.fixture@localiza.com"
        )
        CorporateIdentity.objects.create(
            user=self.user, email=self.user.email, verified_at=timezone.now()
        )
        self.import_base(timezone.now() - timedelta(days=1))
        self.episode = Episode.objects.get()
        stage = Stage.objects.create(name="Tratativa sintética")
        self.next_status = Status.objects.create(name="Novo status sintético", stage=stage)
        self.client.force_login(self.user)

    def import_base(self, moment):
        workbook = Workbook()
        sheet = workbook.active
        sheet.append([
            "Placa", "SS", "Distrital", "Etapa Primária", "Tempo Parado (dias)",
            "Nome Fornecedor", "CNPJ Fornecedor", "Segmento",
        ])
        sheet.append([
            "GFA1A11", "SS-BROWSER", "NDE3", "EM SERVICO", 10,
            "OFICINA SINTÉTICA", "1" * 14, "GF",
        ])
        stream = BytesIO()
        workbook.save(stream)
        workbook.close()
        job = ImportJob.objects.create(
            user=self.user, segment="GF", original_name="entrega-sintetica.xlsx",
            stored_file=ContentFile(stream.getvalue(), name="entrega-sintetica.xlsx"),
        )
        self.addCleanup(job.stored_file.delete, save=False)
        with patch("django.utils.timezone.now", return_value=moment):
            confirm(job, None, self.user)

    def import_in_worker(self, moment):
        try:
            self.import_base(moment)
        finally:
            connections.close_all()

    def flow(self, width, theme):
        output = Path(".cache/operafrota-browser")
        output.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                context = browser.new_context(
                    viewport={"width": width, "height": 1000}, locale="pt-BR"
                )
                context.add_cookies([{
                    "name": settings.SESSION_COOKIE_NAME,
                    "value": self.client.cookies[settings.SESSION_COOKIE_NAME].value,
                    "domain": urlsplit(self.live_server_url).hostname,
                    "path": "/", "httpOnly": True, "secure": False, "sameSite": "Lax",
                }])
                context.add_init_script(
                    f"localStorage.setItem('operafrota-theme', '{theme}')"
                )
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                origin = reverse("vehicles:list") + "?fornecedor=" + "1" * 14
                page.goto(self.live_server_url + origin)
                page.get_by_role("link", name="GFA1A11", exact=True).click()
                page.get_by_role("link", name="Atualizar", exact=True).click()
                expect(page.locator('[name="comment"]')).to_have_value("")
                page.screenshot(path=str(output / f"confirmar-entrega-{width}.png"))
                page.get_by_role("button", name="Confirmar entrega", exact=True).click()
                expect(page.get_by_text("Entrega confirmada", exact=True)).to_be_visible()
                page.get_by_role("link", name="Voltar", exact=True).click()
                expect(page).to_have_url(self.live_server_url + origin)
                page.get_by_role("link", name="Entregas do dia", exact=True).click()
                expect(page.locator('[data-delivery-count="total"]')).to_have_text("1")
                expect(page.locator('[data-delivery-count="GF"]')).to_have_text("1")
                expect(page.get_by_text("Placas com entrega confirmada hoje,", exact=False)).to_be_visible()
                page.screenshot(path=str(output / f"entregas-confirmadas-{width}.png"))

                with ThreadPoolExecutor(max_workers=1) as executor:
                    executor.submit(self.import_in_worker, timezone.now() + timedelta(days=1)).result()
                page.goto(self.live_server_url + origin)
                expect(page.locator("[data-delivery-prorrogated]")).to_have_text("Prorrogado")
                page.screenshot(path=str(output / f"prorrogado-{width}.png"))
                self.assertFalse(page.locator("html").evaluate("element => element.scrollWidth > innerWidth"))
                page.get_by_role("link", name="GFA1A11", exact=True).click()
                expect(page.get_by_text("Prorrogada:", exact=False)).to_be_visible()
                page.get_by_role("link", name="Atualizar", exact=True).click()
                page.locator('[name="status"]').select_option(str(self.next_status.pk))
                page.locator('[name="comment"]').fill("Tratativa atualizada pelo navegador.")
                page.get_by_role("button", name="Registrar atualização", exact=True).click()
                expect(page.locator("[data-delivery-prorrogated]")).to_have_count(0)
                expect(page.get_by_text("Prorrogada:", exact=False)).to_be_visible()
                page.get_by_role("link", name="Voltar", exact=True).click()
                expect(page).to_have_url(self.live_server_url + origin)
                expect(page.locator("[data-delivery-prorrogated]")).to_have_count(0)
                self.assertFalse(page.locator("html").evaluate("element => element.scrollWidth > innerWidth"))
                self.assertEqual(errors, [])
                context.close()
            finally:
                browser.close()
        self.assertEqual(DeliveryConfirmation.objects.count(), 1)

    def test_desktop_confirmation_and_status_followup(self):
        self.flow(1440, "light")

    def test_mobile_confirmation_and_status_followup(self):
        self.flow(390, "dark")
