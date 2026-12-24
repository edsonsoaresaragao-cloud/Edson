import re
from html import unescape
from urllib.parse import parse_qs, urlsplit

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.html import strip_tags

from tracking.models import Episode, Status
from . import test_technician_filters as fixtures


class SupplierPlateServiceTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode

    def setUp(self):
        fixtures.TechnicianFilterTests.setUp(self)

    def another_episode(self, base=None, **changes):
        base = base or self.a1
        values = {
            "vehicle": base.vehicle,
            "supplier": base.supplier,
            "service_order": "2VJKV3/10",
            "region": base.region,
            "stage": base.stage,
            "status": base.status,
            "entry_at": base.entry_at,
            "created_by": self.admin,
        }
        return Episode.objects.create(**{**values, **changes})

    def detail(self, supplier=None):
        response = self.client.get(
            reverse("suppliers:detail", args=[(supplier or self.supplier_a).pk])
        )
        self.assertEqual(response.status_code, 200)
        return response

    def plate_rows(self, response):
        return dict(
            re.findall(
                r'<tr data-supplier-plate="([^"]+)">(.*?)</tr>',
                response.content.decode(),
                flags=re.S,
            )
        )

    def cell_lines(self, body):
        return [
            [
                unescape(strip_tags(item)).strip()
                for item in re.findall(
                    r"<(?:a|span)\b[^>]*>(.*?)</(?:a|span)>", cell, flags=re.S
                )
            ]
            for cell in re.findall(r"<td[^>]*>(.*?)</td>", body, flags=re.S)
        ]

    def test_one_table_row_per_plate_contains_all_ss_and_corresponding_data(self):
        self.a1.vehicle.plate = "TYK0F00"
        self.a1.vehicle.save()
        self.a1.service_order = "2W3SX6/10"
        self.a1.bi_idle_days = 29
        self.a1.save()
        self.a2.supplier = self.supplier_a
        self.a2.save()
        parts = Status.objects.create(name="PEÇAS", stage=self.stage)
        second = self.another_episode(
            bi_idle_days=105, status=parts, assigned_to=self.owner
        )
        before = list(Episode.all_objects.order_by("pk").values())
        response = self.detail()
        rows = self.plate_rows(response)
        self.assertEqual(list(rows), ["DEF2G45", "TYK0F00"])
        body = rows["TYK0F00"]
        self.assertEqual(
            self.cell_lines(body),
            [
                ["TYK0F00"],
                ["2VJKV3/10", "2W3SX6/10"],
                ["105", "29"],
                ["PEÇAS", "Situação teste"],
                ["owner_a", "-"],
            ],
        )
        self.assertNotIn("rowspan", body)
        self.assertNotIn("<tr", body)
        self.assertContains(response, ">TYK0F00</a>", count=1)
        for episode in [self.a1, second]:
            url = reverse("tracking:detail", args=[episode.pk])
            link = unescape(
                re.search(
                    r'href="([^"]+)">' + re.escape(episode.service_order) + r"</a>",
                    body,
                ).group(1)
            )
            self.assertEqual(urlsplit(link).path, url)
            self.assertEqual(
                parse_qs(urlsplit(link).query)["return_to"],
                [reverse("suppliers:detail", args=[self.supplier_a.pk])],
            )
        self.assertEqual(list(Episode.all_objects.order_by("pk").values()), before)

    def test_ss_from_other_suppliers_closed_or_deleted_do_not_enter_the_cell(self):
        for changes in [
            {"service_order": "SS-OUTRO-FORNECEDOR", "supplier": self.supplier_b},
            {"service_order": "SS-ENCERRADA", "closed_at": timezone.now()},
            {"service_order": "SS-EXCLUIDA", "is_deleted": True},
        ]:
            self.another_episode(**changes)
        response = self.detail()
        cells = self.cell_lines(self.plate_rows(response)["ABC1D23"])
        self.assertEqual(cells[1], [self.a1.service_order])
        for ss in ["SS-OUTRO-FORNECEDOR", "SS-ENCERRADA", "SS-EXCLUIDA"]:
            self.assertNotContains(response, ss)

    def test_unification_keeps_ss_outside_the_authorized_portfolio_private(self):
        self.b.service_order = "SS-VISIVEL"
        self.b.assigned_to = self.owner
        self.b.save()
        hidden = self.another_episode(
            base=self.b, service_order="SS-NAO-AUTORIZADA", assigned_to=self.other
        )
        self.client.force_login(self.owner)
        response = self.detail(self.supplier_b)
        cells = self.cell_lines(self.plate_rows(response)["GHI3J67"])
        self.assertEqual(cells[1], ["SS-VISIVEL"])
        self.assertNotContains(response, hidden.service_order)
        self.assertNotContains(response, reverse("tracking:detail", args=[hidden.pk]))

    def test_supplier_without_current_plates_preserves_nps_and_visits(self):
        self.a1.closed_at = timezone.now()
        self.a1.save()
        response = self.detail()
        self.assertEqual(self.plate_rows(response), {})
        self.assertContains(response, "Nenhuma placa atual neste fornecedor.")
        self.assertContains(response, self.supplier_a.display_name)
        self.assertContains(response, "20 respostas")
        self.assertContains(response, "Visitas")
