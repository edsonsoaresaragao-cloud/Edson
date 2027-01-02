"""Weekly production and negotiated goals, always with synthetic records."""

from datetime import date, datetime
from importlib import import_module
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from audits.models import AuditEvent
from dashboards.technician_panel import TechnicianPanel, last_closed_week
from suppliers.models import SupplierTechnicianReference, TechnicianWeeklyGoal
from suppliers.technician_directory import save_technician, sync_technicians
from suppliers.technician_goals import effective_goal, set_weekly_goal
from tracking.deliveries import confirm_delivery
from tracking.models import (
    DailySnapshot,
    DailySnapshotItem,
    DeliveryConfirmation,
    Episode,
    Stage,
    Status,
)
from tracking.services import close_episode, reopen_episode
from vehicles.models import Region, Supplier, Vehicle
from . import test_monitoring_import_sync as imports
from . import test_operations as fixtures

WEEK = date(2026, 12, 14)
CURRENT = date(2026, 12, 21)
NOW = datetime.fromisoformat("2026-12-23T11:00:00-03:00")
TAX, OTHER, LOOSE = "01234567000189", "23456789000188", "34567890000177"


class TechnicianPanelTests(TestCase):
    row = imports.MonitoringImportSyncTests.row
    upload = imports.MonitoringImportSyncTests.upload
    confirm_import = imports.MonitoringImportSyncTests.confirm

    def setUp(self):
        self.enterContext(timezone.override("America/Sao_Paulo"))
        self.clock = self.enterContext(
            patch("django.utils.timezone.now", return_value=NOW)
        )
        fixtures.OperationsTests.setUp(self)
        self.nde3 = Region.objects.create(code="NDE3", name="NDE3 sintético")
        self.nde4 = Region.objects.create(code="NDE4", name="NDE4 sintético")
        self.stage = Stage.objects.create(name="Etapa sintética")
        self.status = Status.objects.create(name="Status sintético", stage=self.stage)
        self.ana = self.technician("Ana Sintética", self.nde3)
        self.bia = self.technician("Bia Sintética", self.nde4)
        self.supplier = self.make_supplier(TAX, "Oficina Alfa", self.ana)
        self.other = self.make_supplier(OTHER, "Oficina Beta", self.bia)
        self.loose = self.make_supplier(LOOSE, "Oficina Sem Técnico")
        self.url = reverse("technician_panel")

    def technician(self, name, region):
        return save_technician(actor=self.admin, name=name, origin_region=region)

    def link(self, tax, technician):
        return SupplierTechnicianReference.objects.update_or_create(
            tax_id=tax,
            defaults={
                "technician": technician,
                "technician_name": technician.name,
                "reviewed_by": self.admin,
            },
        )[0]

    def make_supplier(self, tax, name, technician=None):
        supplier = Supplier.objects.create(
            tax_id=tax, display_name=name, legal_name=name, region=self.nde3
        )
        if technician:
            self.link(tax, technician)
        return supplier

    def episode(self, plate, order, supplier=None, **values):
        return Episode.objects.create(
            vehicle=Vehicle.objects.get_or_create(
                plate=plate, defaults={"segment": "GF"}
            )[0],
            service_order=order,
            supplier=supplier or self.supplier,
            **{
                "region": self.nde3,
                "stage": self.stage,
                "status": self.status,
                "created_by": self.admin,
                "entry_at": NOW,
                "bi_present": False,
                **values,
            },
        )

    def conclude(self, episode, moment="2026-12-16T10:00:00-03:00"):
        self.clock.return_value = datetime.fromisoformat(moment)
        confirm_delivery(episode=episode, user=self.admin, comment="Sintético.")
        self.clock.return_value = NOW
        return episode

    def done(self, plate, order, supplier=None, moment="2026-12-16T10:00:00-03:00"):
        return self.conclude(self.episode(plate, order, supplier), moment)

    def base(self, day, *pairs):
        snapshot = DailySnapshot.objects.create(
            snapshot_date=day, segment="GF", stock=len(pairs)
        )
        DailySnapshotItem.objects.bulk_create(
            DailySnapshotItem(snapshot=snapshot, plate=plate, service_order=order)
            for plate, order in pairs
        )

    def goal(self, technician, plates, monday=WEEK):
        return TechnicianWeeklyGoal.objects.create(
            technician=technician,
            plates=plates,
            valid_from=monday,
            updated_by=self.admin,
        )

    def panel(self, monday=WEEK, user=None):
        return TechnicianPanel(user or self.admin, monday)

    def realized(self, technician=None, monday=WEEK):
        return self.panel(monday).technician_row((technician or self.ana).pk)[
            "realized"
        ]

    def save(self, technician=None, client=None, **changes):
        technician = technician or self.ana
        url = reverse("operations:technician_edit", args=[technician.pk])
        page = self.client.get(url)
        return (client or self.client).post(
            url,
            {
                "name": technician.name,
                "origin_region": technician.origin_region_id,
                "revision": page.context["form"].initial["revision"],
                "weekly_goal": "",
                "goal_valid_from": CURRENT.isoformat(),
                **changes,
            },
        )

    # Production unit
    def test_ss_with_three_plates_counts_three(self):
        for plate in ("AAA1A11", "AAA1A12", "AAA1A13"):
            self.done(plate, "SS-1")
        self.assertEqual(self.realized(), 3)

    def test_same_plate_in_two_service_orders_counts_two(self):
        self.done("AAA1A11", "SS-1")
        self.done("AAA1A11", "SS-2")
        self.assertEqual(self.realized(), 2)

    def test_repeated_pair_counts_once_in_its_first_week(self):
        episode = self.done("AAA1A11", "SS-1")
        self.conclude(episode, "2026-12-17T10:00:00-03:00")
        self.done("AAA1A11", " ss 1 ", moment="2026-12-18T10:00:00-03:00")
        self.conclude(episode, "2026-12-22T10:00:00-03:00")
        self.assertEqual(DeliveryConfirmation.objects.count(), 4)
        self.assertEqual(self.realized(), 1)
        self.assertEqual(self.realized(monday=CURRENT), 0)

    def test_open_service_order_does_not_count(self):
        self.episode("AAA1A11", "SS-1", bi_present=True)
        self.assertEqual(self.realized(), 0)

    def test_pair_in_a_later_base_is_open_again_until_a_new_confirmation(self):
        episode = self.done("AAA1A11", "SS-1")
        self.done("AAA1A12", "SS-1")
        self.base(date(2026, 12, 16), ("AAA1A11", "SS-1"), ("AAA1A12", "SS-1"))
        self.assertEqual(self.realized(), 2)
        self.base(date(2026, 12, 21), ("AAA1A11", "SS-1"))
        self.assertEqual(self.realized(), 1)
        self.conclude(episode, "2026-12-22T10:00:00-03:00")
        self.assertEqual(self.realized(), 1)
        self.assertEqual(self.realized(monday=CURRENT), 1)

    def test_reopened_follow_up_does_not_count(self):
        episode = self.done("AAA1A11", "SS-1")
        close_episode(episode, self.admin, "Fechamento sintético")
        self.assertEqual(self.realized(), 1)
        reopen_episode(episode, self.admin, "Reabertura sintética")
        self.assertEqual(self.realized(), 0)

    def test_imported_base_of_next_day_reopens_and_reimport_does_not_duplicate(self):
        def load(moment):
            self.clock.return_value = datetime.fromisoformat(moment)
            self.client.force_login(self.admin)
            self.confirm_import(self.upload([self.row("AAA1A11", "SS-9")]))

        load("2026-12-16T08:00:00-03:00")
        self.link("1" * 14, self.ana)
        episode = Episode.objects.get(service_order="SS-9")
        self.conclude(episode, "2026-12-16T10:00:00-03:00")
        load("2026-12-16T12:00:00-03:00")
        self.clock.return_value = NOW
        self.assertEqual(self.realized(), 1)
        load("2026-12-17T08:00:00-03:00")
        self.clock.return_value = NOW
        self.assertEqual(self.realized(), 0)

    # Week
    def test_week_limits_use_sao_paulo_time(self):
        self.done("AAA1A11", "SS-1", moment="2026-12-13T23:59:59-03:00")
        self.done("AAA1A12", "SS-2", moment="2026-12-14T00:00:00-03:00")
        self.done("AAA1A13", "SS-3", moment="2026-12-20T23:59:59-03:00")
        self.done("AAA1A14", "SS-4", moment="2026-12-21T00:00:00-03:00")
        plates = {
            item["plate"]
            for item in self.panel().technician_row(self.ana.pk)["conclusions"]
        }
        self.assertEqual(plates, {"AAA1A12", "AAA1A13"})
        self.assertEqual(self.realized(monday=date(2026, 12, 7)), 1)
        self.assertEqual(self.realized(monday=CURRENT), 1)

    def test_default_is_last_closed_week_and_any_day_selects_its_monday(self):
        self.assertEqual(last_closed_week(), WEEK)
        self.assertEqual(self.client.get(self.url).context["panel"].monday, WEEK)
        response = self.client.get(self.url, {"semana": "2026-12-20"})
        self.assertEqual(response.context["panel"].monday, WEEK)
        self.assertContains(response, 'value="2026-12-14"')

    # Technician
    def test_supplier_link_by_cnpj_and_unlinked_conclusions_stay_visible(self):
        self.supplier.tax_id = "01.234.567/0001-89"
        self.supplier.save()
        self.done("AAA1A11", "SS-1")
        self.done("AAA1A12", "SS-2", self.other)
        self.done("AAA1A13", "SS-3", self.loose)
        orphan = self.episode("AAA1A14", "SS-4")
        Episode.objects.filter(pk=orphan.pk).update(supplier=None)
        orphan.refresh_from_db()
        self.conclude(orphan)
        panel = self.panel()
        self.assertEqual(panel.technician_row(self.ana.pk)["realized"], 1)
        self.assertEqual(panel.technician_row(self.bia.pk)["realized"], 1)
        self.assertEqual(panel.unlinked["realized"], 2)
        response = self.client.get(self.url)
        self.assertContains(response, 'data-technician="sem-tecnico"')
        self.assertEqual(response.context["totals"]["realized"], 4)
        filtered = self.client.get(self.url, {"nde": "NDE3"})
        self.assertContains(filtered, "data-unlinked")
        self.assertContains(filtered, 'data-technician="sem-tecnico"')
        self.assertEqual(filtered.context["unlinked"]["realized"], 2)
        self.assertEqual(filtered.context["totals"]["realized"], 3)
        detail = self.client.get(reverse("technician_panel_unlinked"))
        self.assertContains(detail, "data-conclusion", count=2)
        self.assertContains(detail, "Sem vínculo")

    def test_login_user_assigned_to_the_plate_is_not_taken_as_technician(self):
        episode = self.episode("AAA1A11", "SS-1", self.loose, assigned_to=self.operator)
        self.conclude(episode)
        self.assertEqual(self.panel().unlinked["realized"], 1)

    def test_detail_has_one_line_per_realized_pair_with_the_link_origin(self):
        for index in range(60):
            self.done(f"AAA{index // 10}A1{index % 10}", f"SS-{index}")
        row = self.panel().technician_row(self.ana.pk)
        response = self.client.get(
            reverse("technician_panel_detail", args=[self.ana.pk]),
            {"semana": WEEK.isoformat()},
        )
        self.assertEqual(row["realized"], 60)
        self.assertContains(response, "data-conclusion", count=60)
        self.assertContains(response, "<td>CNPJ</td>", count=60, html=True)
        self.assertContains(response, "01.234.567/0001-89")
        self.assertContains(response, "16/12/2026 10:00")

    # Percent and goals
    def test_percent_of_goal_and_without_goal(self):
        self.goal(self.ana, 25)
        for index in range(14):
            self.done(f"AAA{index // 10}A1{index % 10}", "SS-1")
        row = self.panel().technician_row(self.ana.pk)
        self.assertEqual((row["goal"], row["realized"], row["percent"]), (25, 14, 56))
        response = self.client.get(self.url)
        self.assertContains(response, "<strong>56%</strong>", html=True)
        self.assertContains(response, "is-below")
        self.assertIsNone(self.panel().technician_row(self.bia.pk)["percent"])
        self.assertContains(response, "Sem meta")
        self.goal(self.bia, 0)
        self.assertIsNone(self.panel().technician_row(self.bia.pk)["percent"])

    def test_bar_stops_at_one_hundred_and_text_keeps_the_real_value(self):
        self.goal(self.ana, 2)
        for plate in ("AAA1A11", "AAA1A12", "AAA1A13"):
            self.done(plate, "SS-1")
        response = self.client.get(self.url, {"nde": "NDE3"})
        self.assertContains(response, "<strong>150%</strong>", html=True)
        self.assertContains(response, 'aria-valuemax="100" aria-valuenow="100"')
        self.assertContains(response, "is-reached")

    def test_almost_reached_goal_is_not_rounded_to_one_hundred(self):
        self.goal(self.ana, 3000)
        panel = self.panel()
        row = panel.technician_row(self.ana.pk)["group"]
        row.conclusions = [{}] * 2999
        self.assertEqual(row.row(3000)["percent"], 99.9)
        self.assertFalse(row.row(3000)["reached"])

    def test_totals_use_only_technicians_with_goal_and_keep_zero_production(self):
        self.goal(self.ana, 4)
        idle = self.technician("Cida Sintética", self.nde4)
        self.goal(idle, 6)
        self.done("AAA1A11", "SS-1")
        self.done("AAA1A12", "SS-2", self.other)
        response = self.client.get(self.url)
        self.assertContains(response, f'data-technician="{idle.pk}"')
        totals = response.context["totals"]
        self.assertEqual((totals["goal"], totals["realized"]), (10, 2))
        self.assertEqual(totals["percent"], 10)

    def test_goal_change_preserves_previous_week_and_is_audited(self):
        self.goal(self.ana, 25)
        response = self.save(weekly_goal="30")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(effective_goal(self.ana, WEEK), 25)
        self.assertEqual(effective_goal(self.ana, CURRENT), 30)
        self.assertEqual(effective_goal(self.ana, date(2027, 3, 1)), 30)
        event = AuditEvent.objects.get(action="technician.goal")
        self.assertEqual((event.user, event.created_at), (self.admin, NOW))
        self.assertEqual(event.before, {"plates": 25})
        self.assertEqual(event.after, {"plates": 30, "valid_from": "2026-12-21"})
        page = self.client.get(
            reverse("operations:technician_edit", args=[self.ana.pk])
        )
        self.assertContains(page, "<td>25</td>", html=True)
        self.assertContains(page, "<td>30</td>", html=True)
        self.save(weekly_goal="30")
        self.assertEqual(AuditEvent.objects.filter(action="technician.goal").count(), 1)
        self.save(weekly_goal="")
        self.assertIsNone(effective_goal(self.ana, CURRENT))
        self.assertEqual(effective_goal(self.ana, WEEK), 25)

    def test_future_goal_starts_on_its_monday(self):
        self.save(weekly_goal="12", goal_valid_from="2026-12-31")
        self.assertIsNone(effective_goal(self.ana, CURRENT))
        self.assertEqual(effective_goal(self.ana, date(2026, 12, 28)), 12)

    def test_goal_is_validated_on_the_server(self):
        for changes, field in (
            ({"weekly_goal": "-1"}, "weekly_goal"),
            ({"weekly_goal": "2.5"}, "weekly_goal"),
            ({"weekly_goal": "abc"}, "weekly_goal"),
            (
                {"weekly_goal": "5", "goal_valid_from": "1999-12-20"},
                "goal_valid_from",
            ),
        ):
            with self.subTest(changes):
                response = self.save(name="Nome Recusado", **changes)
                self.assertEqual(response.status_code, 200)
                self.assertIn(field, response.context["form"].errors)
        self.ana.refresh_from_db()
        self.assertEqual(self.ana.name, "Ana Sintética")
        self.assertFalse(TechnicianWeeklyGoal.objects.exists())
        for value in (-1, True, "5", 1.5):
            with self.assertRaises(ValidationError):
                set_weekly_goal(actor=self.admin, technician=self.ana, plates=value)

    def test_list_shows_goal_without_extra_queries_and_form_has_limits(self):
        url = reverse("operations:technicians")
        with CaptureQueriesContext(connection) as few:
            self.assertContains(self.client.get(url), "Negociado/semana")
        for index in range(10):
            self.goal(self.technician(f"Extra {index}", self.nde3), index)
        with CaptureQueriesContext(connection) as many:
            self.client.get(url)
        self.assertEqual(len(few), len(many))
        page = self.client.get(
            reverse("operations:technician_edit", args=[self.ana.pk])
        )
        self.assertContains(page, 'min="0"')
        self.assertContains(page, 'step="1"')
        self.assertContains(page, 'value="2026-12-21"')

    def test_imports_and_name_sync_preserve_the_goal(self):
        self.goal(self.ana, 25)
        before = list(TechnicianWeeklyGoal.objects.values())
        self.supplier.owner_source_name = "Ana Sintética"
        self.supplier.save()
        self.confirm_import(self.upload([self.row("AAA1A11", "SS-1")]))
        sync_technicians()
        self.client.post(reverse("operations:technicians"), {"action": "sync"})
        self.assertEqual(list(TechnicianWeeklyGoal.objects.values()), before)

    def test_goal_requires_administrator_including_direct_requests(self):
        manager = self.operator
        manager.user_permissions.add(
            Permission.objects.get(codename="view_all_episodes")
        )
        manager.groups.add(Group.objects.get_or_create(name="GESTOR")[0])
        client = Client()
        client.force_login(manager)
        self.assertNotEqual(self.save(client=client, weekly_goal="9").status_code, 200)
        self.save(client=Client(), weekly_goal="9")
        with self.assertRaises(PermissionDenied):
            set_weekly_goal(actor=manager, technician=self.ana, plates=9)
        self.assertFalse(TechnicianWeeklyGoal.objects.exists())
        self.assertEqual(client.get(self.url).status_code, 200)

    # Panel
    def test_portfolio_parked_and_averages(self):
        second = self.make_supplier("45678901000166", "Oficina Gama", self.ana)
        self.done("AAA1A11", "SS-1")
        self.done("AAA1A12", "SS-2")
        self.episode("BBB1A11", "SS-3", second, bi_present=True, bi_idle_days=10)
        self.episode("BBB1A11", "SS-4", second, bi_present=True, bi_idle_days=30)
        self.episode("BBB1A12", "SS-5", self.other, bi_present=True, bi_idle_days=50)
        self.episode(
            "BBB1A13", "SS-6", self.other, bi_present=True, closed_at=NOW
        )
        response = self.client.get(self.url, {"nde": "NDE3"})
        row = response.context["rows"][0]
        self.assertEqual(
            [
                row[key]
                for key in (
                    "portfolio",
                    "active_suppliers",
                    "per_supplier",
                    "idle_suppliers",
                    "parked",
                    "idle_days",
                )
            ],
            [2, 1, 2, 1, 1, 30],
        )
        averages = response.context["panel"].averages
        self.assertEqual(averages["technicians"], 2)
        self.assertEqual(averages["realized"], 1)
        self.assertEqual(averages["active_suppliers"], 0.5)
        self.assertEqual(averages["idle_days"], 40)
        self.assertEqual(response.context["summary"]["realized"], 2)
        trends = row["trends"]
        self.assertEqual(
            (trends["realized"]["symbol"], trends["realized"]["better"]), ("▲", True)
        )
        self.assertEqual(
            (trends["idle_days"]["symbol"], trends["idle_days"]["better"]),
            ("▼", True),
        )
        self.assertIsNone(trends["parked"])
        self.assertContains(response, "posição atual, e não a da semana filtrada")
        other = self.panel().technician_row(self.bia.pk)
        self.assertIsNone(other["per_supplier"])
        self.assertFalse(other["trends"]["realized"]["better"])
        self.assertFalse(other["trends"]["idle_days"]["better"])

    def test_filters_order_and_invalid_values(self):
        self.done("AAA1A11", "SS-1")

        def names(**params):
            rows = self.client.get(self.url, params).context["rows"]
            return [row["name"] for row in rows]

        self.assertEqual(names(), ["Ana Sintética", "Bia Sintética"])
        self.assertEqual(names(ordem="tecnico", dir="desc")[0], "Bia Sintética")
        self.assertEqual(names(ordem="realizado", dir="asc")[0], "Bia Sintética")
        self.assertEqual(names(ordem="atingimento"), names())
        self.assertEqual(names(q="BIA sintetica"), ["Bia Sintética"])
        self.assertEqual(names(nde="NDE3"), ["Ana Sintética"])
        self.assertContains(
            self.client.get(self.url, {"q": "inexistente"}), "Nenhum técnico encontrado"
        )
        for params in (
            {"semana": "invalida"},
            {"semana": "0001-01-01"},
            {"semana": "2027-01-10"},
            {"nde": "INEXISTENTE"},
        ):
            with self.subTest(params):
                response = self.client.get(self.url, params)
                self.assertContains(response, "Corrija os filtros")
                self.assertNotIn("panel", response.context)

    def test_error_state_and_menu(self):
        response = self.client.get(self.url)
        self.assertContains(response, "<span>Painel Técnicos</span>", html=True)
        with patch(
            "dashboards.technician_views.TechnicianPanel", side_effect=DatabaseError
        ), self.assertLogs("dashboards.technician_views", "ERROR"):
            response = self.client.get(self.url)
        self.assertContains(
            response, "Não foi possível calcular o painel", status_code=503
        )

    def test_restricted_user_sees_only_the_authorized_portfolio(self):
        Supplier.objects.filter(pk=self.supplier.pk).update(owner=self.operator)
        self.done("AAA1A11", "SS-1")
        self.done("AAA1A12", "SS-2", self.other)
        self.done("AAA1A13", "SS-3", self.loose)
        self.client.force_login(self.operator)
        response = self.client.get(self.url)
        self.assertEqual(
            [row["name"] for row in response.context["rows"]], ["Ana Sintética"]
        )
        self.assertEqual(response.context["totals"]["realized"], 1)
        self.assertEqual(response.context["panel"].averages["technicians"], 2)
        self.assertNotContains(response, "Bia Sintética")
        detail = reverse("technician_panel_detail", args=[self.bia.pk])
        self.assertEqual(self.client.get(detail).status_code, 404)
        unlinked = self.client.get(reverse("technician_panel_unlinked"))
        self.assertNotContains(unlinked, "AAA1A13")
        self.operator.user_permissions.clear()
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_query_count_does_not_grow_with_the_data(self):
        self.done("AAA1A11", "SS-1")
        with CaptureQueriesContext(connection) as few:
            self.client.get(self.url)
        for index in range(15):
            technician = self.technician(f"Extra {index}", self.nde3)
            supplier = self.make_supplier(f"{index + 50}678901000166", "X", technician)
            self.done(f"CCC{index // 10}A1{index % 10}", "SS-1", supplier)
        with CaptureQueriesContext(connection) as many:
            self.client.get(self.url)
        self.assertEqual(len(few), len(many))

    def test_migrations_only_add_reversible_structures(self):
        for name in (
            "suppliers.migrations.0009_technician_weekly_goal",
            "tracking.migrations.0016_production_indexes",
        ):
            for operation in import_module(name).Migration.operations:
                self.assertTrue(operation.reversible)
                self.assertIn(type(operation).__name__, {"CreateModel", "AddIndex"})
        self.assertTrue(apps.get_model("suppliers", "TechnicianWeeklyGoal"))
