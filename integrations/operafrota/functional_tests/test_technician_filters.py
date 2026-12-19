import csv
from datetime import timedelta
from html.parser import HTMLParser
from io import StringIO
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from corporate_access.models import CorporateIdentity
from suppliers.models import NPSSnapshot, SupplierVisit
from tracking.models import DailySnapshot, Episode, Stage, Status
from vehicles.models import Region, Supplier, Vehicle

TECHNICIAN = "Técnica Ágata"
LEGACY = "Camila da Rede"
OTHER = "Técnico Beto"


class LinkCollector(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.links = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs).get("href", ""))


class TechnicianFilterTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser(
            "tech_admin",
            "tech.admin.fixture@localiza.com",
            "Synthetic-Filter-Access-12!",
        )
        self.owner = User.objects.create_user(
            "owner_a",
            email="owner.a.fixture@localiza.com",
            first_name="Técnica",
            last_name="Ágata",
        )
        self.other = User.objects.create_user(
            "owner_b",
            email="owner.b.fixture@localiza.com",
            first_name="Técnico",
            last_name="Beto",
        )
        self.username_only = User.objects.create_user(
            "Equipe #4", email="owner.c.fixture@localiza.com"
        )
        for user in [self.admin, self.owner]:
            CorporateIdentity.objects.create(
                user=user, email=user.email, verified_at=timezone.now()
            )
        self.owner.user_permissions.add(
            *Permission.objects.filter(codename__in=["view_episode", "export_episode"])
        )
        self.north = Region.objects.create(name="Norte teste", code="NORTE-FIX")
        self.south = Region.objects.create(name="Sul teste", code="SUL-FIX")
        self.stage = Stage.objects.create(name="Etapa teste")
        self.status = Status.objects.create(name="Situação teste", stage=self.stage)
        self.supplier_a = self.supplier(
            "1", "Oficina Ágata Centro", self.owner, source="Nome antigo da planilha"
        )
        self.supplier_a2 = self.supplier("2", "Oficina Ágata Sul", self.owner)
        self.supplier_b = self.supplier("3", "Oficina Beto", self.other)
        self.supplier_legacy = self.supplier("4", "Oficina da Rede", source=LEGACY)
        self.supplier_username = self.supplier(
            "5", "Oficina Equipe", self.username_only
        )
        self.a1 = self.episode("ABC1D23", self.supplier_a, region=self.north)
        self.a2 = self.episode(
            "DEF2G45", self.supplier_a2, region=self.south, segment="RAC"
        )
        self.b = self.episode("GHI3J67", self.supplier_b)
        self.legacy = self.episode("JKL4M89", self.supplier_legacy, assigned=self.owner)
        self.unassigned = self.episode("MNO5P01", None)
        self.named = self.episode("QRS6T23", self.supplier_username)
        today = timezone.localdate()
        for supplier in [self.supplier_a, self.supplier_b, self.supplier_legacy]:
            NPSSnapshot.objects.create(
                supplier=supplier,
                reference_period=today.replace(day=1),
                nps=80,
                responses=20,
            )
        SupplierVisit.objects.create(
            supplier=self.supplier_a, visited_at=today, visited_by=self.admin
        )
        SupplierVisit.objects.create(
            supplier=self.supplier_b, visited_at=today, visited_by=self.admin
        )
        DailySnapshot.objects.create(
            snapshot_date=today, segment="GF", stock=20, entries=5, exits=2
        )
        DailySnapshot.objects.create(
            snapshot_date=today - timedelta(days=1), segment="GF", stock=17
        )
        self.client.force_login(self.admin)

    def supplier(self, number, name, owner=None, source=""):
        return Supplier.objects.create(
            tax_id=number * 14,
            legal_name=name,
            display_name=name,
            owner=owner,
            owner_source_name=source,
            region=self.north,
        )

    def episode(self, plate, supplier, region=None, segment="GF", assigned=None):
        vehicle = Vehicle.objects.create(plate=plate, segment=segment)
        return Episode.objects.create(
            vehicle=vehicle,
            service_order="SS-" + plate,
            region=region or self.north,
            supplier=supplier,
            assigned_to=assigned,
            stage=self.stage,
            status=self.status,
            entry_at=timezone.now() - timedelta(days=3),
            bi_idle_days=10,
            created_by=self.admin,
        )

    def plates(self, response):
        return {
            episode.vehicle.plate for episode in response.context["page"].object_list
        }

    def test_choices_include_registered_imported_username_and_unassigned_names(self):
        for path in ["/", "/veiculos/"]:
            response = self.client.get(path)
            self.assertEqual(
                set(response.context["technicians"]),
                {TECHNICIAN, LEGACY, OTHER, "Equipe #4", "Sem responsável"},
            )
            self.assertNotIn("Nome antigo da planilha", response.context["technicians"])
            html = response.content.decode()
            self.assertLess(html.index('name="regiao"'), html.index('name="tecnico"'))
            self.assertLess(
                html.index('name="tecnico"'), html.index('name="fornecedor"')
            )

    def test_monitoring_and_csv_use_the_same_displayed_technician(self):
        response = self.client.get("/veiculos/", {"tecnico": TECHNICIAN})
        self.assertEqual(self.plates(response), {"ABC1D23", "DEF2G45"})
        self.assertEqual(response.context["selected_technician"], TECHNICIAN)
        response = self.client.get(
            reverse("vehicles:export_csv"), {"tecnico": TECHNICIAN}
        )
        rows = list(csv.reader(StringIO(response.content.decode("utf-8-sig"))))
        self.assertEqual({row[0] for row in rows[1:]}, {"ABC1D23", "DEF2G45"})

    def test_imported_unassigned_and_username_only_filters_work(self):
        for name, plate in [
            (LEGACY, "JKL4M89"),
            ("Sem responsável", "MNO5P01"),
            ("Equipe #4", "QRS6T23"),
        ]:
            with self.subTest(name=name):
                response = self.client.get("/veiculos/", {"tecnico": name})
                self.assertEqual(self.plates(response), {plate})
                response = self.client.get("/", {"tecnico": name})
                self.assertEqual(response.context["total"], 1)
                self.assertEqual(response.context["by_owner"][0]["name"], name)

    def test_filters_combine_with_region_supplier_segment_and_plate(self):
        filters = {
            "tecnico": TECHNICIAN,
            "regiao": self.north.pk,
            "fornecedor": "Ágata Centro",
            "segmento": "GF",
        }
        self.assertEqual(
            self.plates(self.client.get("/veiculos/", {**filters, "q": "ABC1D23"})),
            {"ABC1D23"},
        )
        response = self.client.get("/", filters)
        self.assertEqual(response.context["total"], 1)
        self.assertEqual(response.context["by_owner"][0]["portfolio"], 1)
        self.assertEqual(
            self.client.get("/", {**filters, "segmento": "RAC"}).context["total"], 0
        )
        self.assertEqual(
            self.plates(self.client.get("/veiculos/", {**filters, "segmento": "RAC"})),
            set(),
        )

    def test_dashboard_aggregates_and_tab_remain_scoped_to_the_technician(self):
        response = self.client.get("/", {"tecnico": TECHNICIAN, "tab": "prod"})
        self.assertEqual(response.context["active_tab"], "prod")
        self.assertEqual(response.context["total"], 2)
        self.assertEqual(
            [row["name"] for row in response.context["by_owner"]], [TECHNICIAN]
        )
        self.assertEqual(response.context["visited"], 1)
        self.assertEqual(response.context["pending_visits"], 1)
        self.assertEqual(
            [row["supplier__display_name"] for row in response.context["nps_rows"]],
            [self.supplier_a.display_name],
        )
        self.assertContains(response, 'name="tab" id="dashboard-tab" value="prod"')
        self.assertContains(
            response,
            'id="prod" role="tabpanel" aria-labelledby="tab-prod" class="tab-pane show active"',
        )
        self.assertEqual(
            self.client.get("/", {"tab": "unknown"}).context["active_tab"], "visao"
        )

    def test_aggregate_only_snapshots_do_not_invent_filtered_plate_history(self):
        self.assertIsNone(self.client.get("/").context["new"])
        response = self.client.get("/", {"tecnico": TECHNICIAN})
        for name in ["new", "finished", "previous_stock", "net"]:
            self.assertIsNone(response.context[name])
        self.assertContains(response, "Histórico ainda sem duas bases detalhadas")

    def test_technician_filter_and_choices_do_not_expand_the_users_portfolio(self):
        self.client.force_login(self.owner)
        for path in ["/", "/veiculos/"]:
            response = self.client.get(path)
            self.assertEqual(set(response.context["technicians"]), {TECHNICIAN, LEGACY})
            response = self.client.get(path, {"tecnico": OTHER})
            self.assertEqual(response.status_code, 200)
            if path == "/":
                self.assertEqual(response.context["total"], 0)
            else:
                self.assertEqual(self.plates(response), set())
            self.assertTrue(response.context["technician_unavailable"])
            self.assertNotContains(response, "Oficina Beto")
        response = self.client.get(reverse("vehicles:export_csv"), {"tecnico": OTHER})
        self.assertNotIn("GHI3J67", response.content.decode("utf-8-sig"))

    def test_pagination_and_csv_links_preserve_the_selected_filters(self):
        for index in range(26):
            self.episode("TES" + str(index).zfill(4), self.supplier_a)
        filters = {
            "tecnico": TECHNICIAN,
            "regiao": self.north.pk,
            "segmento": "GF",
            "page": 2,
        }
        response = self.client.get("/veiculos/", filters)
        self.assertEqual(response.context["page"].number, 2)
        self.assertEqual(response.context["page"].paginator.count, 27)
        relevant = []
        for link in LinkCollector(response.content.decode()).links:
            parsed = urlsplit(link)
            values = parse_qs(parsed.query)
            if parsed.path == reverse("vehicles:export_csv") or "page" in values:
                relevant.append(values)
        self.assertGreaterEqual(len(relevant), 2)
        for values in relevant:
            self.assertEqual(values["tecnico"], [TECHNICIAN])
            self.assertEqual(values["regiao"], [str(self.north.pk)])
            self.assertEqual(values["segmento"], ["GF"])
