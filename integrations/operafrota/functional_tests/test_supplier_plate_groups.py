import re
from html import unescape

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.html import strip_tags

from tracking.models import Episode, Status
from . import test_technician_filters as fixtures


class SupplierPlateGroupTests(TestCase):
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

    def plate_groups(self, response):
        return dict(
            re.findall(
                r'<tbody data-supplier-plate="([^"]+)">(.*?)</tbody>',
                response.content.decode(),
                flags=re.S,
            )
        )

    def row_values(self, body):
        return [
            [
                unescape(strip_tags(cell)).strip()
                for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S)
            ]
            for row in re.findall(r"<tr>(.*?)</tr>", body, flags=re.S)
        ]

    def test_repeated_plate_is_shown_once_with_each_ss_and_its_own_data_and_link(self):
        self.a1.service_order = "2W3SX6/10"
        self.a1.bi_idle_days = 29
        self.a1.assigned_to = self.owner
        self.a1.save()
        self.a2.supplier = self.supplier_a
        self.a2.save()
        parts = Status.objects.create(name="PEÇAS", stage=self.stage)
        second = self.another_episode(
            bi_idle_days=105, status=parts, assigned_to=self.other
        )
        before = list(Episode.all_objects.order_by("pk").values())
        response = self.detail()
        groups = self.plate_groups(response)
        self.assertEqual(list(groups), ["ABC1D23", "DEF2G45"])
        body = groups["ABC1D23"]
        self.assertEqual(
            self.row_values(body),
            [
                ["ABC1D23", "2W3SX6/10", "29", "Situação teste", "owner_a"],
                ["2VJKV3/10", "105", "PEÇAS", "owner_b"],
            ],
        )
        self.assertIn('rowspan="2"', body)
        self.assertContains(response, ">ABC1D23</a>", count=1)
        for episode in [self.a1, second]:
            url = reverse("tracking:detail", args=[episode.pk])
            self.assertIn(f'href="{url}">{episode.service_order}</a>', body)
        self.assertEqual(list(Episode.all_objects.order_by("pk").values()), before)

    def test_other_suppliers_closed_and_deleted_ss_do_not_join_the_plate(self):
        for changes in [
            {"service_order": "SS-OUTRO-FORNECEDOR", "supplier": self.supplier_b},
            {"service_order": "SS-ENCERRADA", "closed_at": timezone.now()},
            {"service_order": "SS-EXCLUIDA", "is_deleted": True},
        ]:
            self.another_episode(**changes)
        response = self.detail()
        body = self.plate_groups(response)["ABC1D23"]
        self.assertEqual(len(self.row_values(body)), 1)
        self.assertIn('rowspan="1"', body)
        for ss in ["SS-OUTRO-FORNECEDOR", "SS-ENCERRADA", "SS-EXCLUIDA"]:
            self.assertNotContains(response, ss)

    def test_same_plate_does_not_expose_another_ss_outside_the_authorized_portfolio(
        self,
    ):
        self.b.service_order = "SS-VISIVEL"
        self.b.assigned_to = self.owner
        self.b.save()
        hidden = self.another_episode(
            base=self.b, service_order="SS-NAO-AUTORIZADA", assigned_to=self.other
        )
        self.client.force_login(self.owner)
        response = self.detail(self.supplier_b)
        body = self.plate_groups(response)["GHI3J67"]
        self.assertEqual(len(self.row_values(body)), 1)
        self.assertContains(response, "SS-VISIVEL")
        self.assertNotContains(response, hidden.service_order)
        self.assertNotContains(response, reverse("tracking:detail", args=[hidden.pk]))

    def test_no_current_plates_preserves_supplier_nps_and_visits(self):
        self.a1.closed_at = timezone.now()
        self.a1.save()
        response = self.detail()
        self.assertEqual(self.plate_groups(response), {})
        self.assertContains(response, "Nenhuma placa atual neste fornecedor.")
        self.assertContains(response, self.supplier_a.display_name)
        self.assertContains(response, "20 respostas")
        self.assertContains(response, "Visitas")
