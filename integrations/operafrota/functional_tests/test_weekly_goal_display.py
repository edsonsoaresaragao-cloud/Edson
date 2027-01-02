"""Selected-week goal editing and the achievement display, using synthetic data."""

from datetime import date
from urllib.parse import parse_qs, urlencode, urlsplit

from django.contrib.auth.models import Group
from django.core.management import call_command
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse

from audits.models import AuditEvent
from suppliers.models import TechnicianWeeklyGoal
from suppliers.technician_goals import effective_goal, set_weekly_goal
from . import test_technician_panel as fixtures


class WeeklyGoalDisplayTests(TestCase):
    technician = fixtures.TechnicianPanelTests.technician
    link = fixtures.TechnicianPanelTests.link
    make_supplier = fixtures.TechnicianPanelTests.make_supplier
    episode = fixtures.TechnicianPanelTests.episode
    conclude = fixtures.TechnicianPanelTests.conclude
    done = fixtures.TechnicianPanelTests.done
    goal = fixtures.TechnicianPanelTests.goal

    def setUp(self):
        fixtures.TechnicianPanelTests.setUp(self)
        self.edit = reverse("operations:technician_edit", args=[self.ana.pk])
        self.directory = reverse("operations:technicians")

    def parameters(self):
        return {
            "semana": fixtures.WEEK.isoformat(),
            "nde": "NDE3",
            "tecnico": str(self.ana.pk),
            "q": "ana",
            "ordem": "realizado",
            "dir": "desc",
        }

    def post_goal(self, url, plates, valid_from=None):
        page = self.client.get(url)
        return self.client.post(
            url,
            {
                "name": self.ana.name,
                "origin_region": self.nde3.pk,
                "revision": page.context["form"].initial["revision"],
                "weekly_goal": plates,
                "goal_valid_from": (
                    valid_from
                    if valid_from is not None
                    else page.context["form"].initial["goal_valid_from"].isoformat()
                ),
            },
        )

    def test_existing_negotiated_value_can_be_applied_to_selected_closed_week(self):
        call_command("setup_roles", verbosity=0)
        self.admin.is_superuser = False
        self.admin.is_staff = False
        self.admin.save()
        self.admin.groups.add(Group.objects.get_or_create(name="ADMINISTRADOR")[0])
        self.goal(self.ana, 25, fixtures.CURRENT)
        self.done("MET1A11", "SS-META")
        params = self.parameters()
        page = self.client.get(self.url, params)
        row = page.context["rows"][0]
        self.assertIsNone(row["goal"])
        self.assertContains(page, "Cadastrada: 25")
        self.assertContains(page, "a partir de 21/12/2026")
        url = row["goal_url"]
        form = self.client.get(url).context["form"]
        self.assertEqual(form.initial["weekly_goal"], 25)
        self.assertEqual(form.initial["goal_valid_from"], fixtures.WEEK)
        self.assertEqual(TechnicianWeeklyGoal.objects.count(), 1)
        result = self.post_goal(url, "2")
        self.assertEqual(result.status_code, 302)
        self.assertEqual(urlsplit(result.url).path, self.url)
        self.assertEqual(
            parse_qs(urlsplit(result.url).query), {k: [v] for k, v in params.items()}
        )
        self.assertEqual(effective_goal(self.ana, fixtures.WEEK), 2)
        self.assertEqual(effective_goal(self.ana, fixtures.CURRENT), 25)
        self.assertIsNone(effective_goal(self.ana, date(2026, 12, 7)))
        event = AuditEvent.objects.get(action="technician.goal")
        self.assertEqual(event.before, {"plates": None})
        self.assertEqual(event.after, {"plates": 2, "valid_from": "2026-12-14"})
        shown = self.client.get(result.url)
        self.assertEqual(shown.context["rows"][0]["goal"], 2)
        self.assertEqual(shown.context["totals"]["percent"], 50)
        self.assertContains(shown, 'aria-valuenow="50.0"')
        self.assertContains(shown, "<strong>50%</strong>", html=True)

    def test_directory_filter_and_edit_keep_the_panel_week_and_return(self):
        self.goal(self.ana, 4, fixtures.WEEK)
        self.goal(self.ana, 8, fixtures.CURRENT)
        panel = self.client.get(self.url, self.parameters())
        listing = self.client.get(panel.context["goal_directory_url"])
        self.assertEqual(listing.context["goal_week"], fixtures.WEEK)
        self.assertEqual(listing.context["page"][0].weekly_goal, 4)
        query = parse_qs(listing.context["list_query"])
        self.assertEqual(query["semana"], ["2026-12-14"])
        self.assertIn("painel", query)
        changed = self.client.get(
            self.directory,
            {**{k: v[0] for k, v in query.items()}, "q": "ana", "nde": "NDE3"},
        )
        edit = self.client.get(self.edit + "?" + changed.context["return_query"])
        self.assertEqual(edit.context["form"].initial["weekly_goal"], 4)
        self.assertEqual(edit.context["form"].initial["goal_valid_from"], fixtures.WEEK)
        self.assertEqual(edit.context["panel_url"], listing.context["panel_url"])

    def test_empty_effective_date_uses_selected_week_and_preserves_later_goal(self):
        self.goal(self.ana, 9, fixtures.CURRENT)
        url = self.edit + "?semana=2026-12-14"
        self.assertEqual(self.post_goal(url, "9", "").status_code, 302)
        self.assertEqual(effective_goal(self.ana, fixtures.WEEK), 9)
        self.assertEqual(effective_goal(self.ana, fixtures.CURRENT), 9)

    def test_explicitly_cleared_week_is_not_prefilled_with_a_later_goal(self):
        self.goal(self.ana, 9, fixtures.CURRENT)
        url = self.edit + "?semana=2026-12-14"
        self.assertEqual(self.post_goal(url, "").status_code, 302)
        self.assertIsNone(
            TechnicianWeeklyGoal.objects.get(
                technician=self.ana, valid_from=fixtures.WEEK
            ).plates
        )
        before = list(TechnicianWeeklyGoal.objects.values())
        page = self.client.get(self.edit, {"semana": "2026-12-14"})
        self.assertIsNone(page.context["form"].initial["weekly_goal"])
        self.assertIsNone(page.context["goal_suggestion"])
        self.assertEqual(list(TechnicianWeeklyGoal.objects.values()), before)

    def test_no_goal_zero_goal_and_zero_achievement_are_distinct(self):
        params = {"semana": fixtures.WEEK, "nde": "NDE3"}
        no_goal = self.client.get(self.url, params)
        self.assertIsNone(no_goal.context["totals"]["goal"])
        self.assertNotContains(no_goal, 'role="progressbar"')
        goal = self.goal(self.ana, 0)
        zero_goal = self.client.get(self.url, params)
        self.assertEqual(zero_goal.context["totals"]["goal"], 0)
        self.assertContains(zero_goal, "Meta 0")
        self.assertNotContains(zero_goal, 'role="progressbar"')
        goal.plates = 2
        goal.save()
        zero_achievement = self.client.get(self.url, params)
        self.assertContains(zero_achievement, 'aria-valuenow="0.0"', count=2)
        self.assertContains(zero_achievement, "<strong>0%</strong>", html=True, count=2)

    def test_invalid_week_is_rejected_and_panel_return_cannot_leave_the_site(self):
        for value in ("not-a-date", "2026-02-31", "1999-12-31"):
            for url in (self.edit, self.directory):
                self.assertEqual(
                    self.client.get(url, {"semana": value}).status_code, 400
                )
        with self.assertRaises(ValidationError):
            set_weekly_goal(
                actor=self.admin,
                technician=self.ana,
                plates=2,
                valid_from=date(1999, 12, 31),
            )
        query = urlencode(
            {
                "semana": "2026-12-14",
                "painel": "https://outside.invalid/?next=//outside.invalid",
            }
        )
        response = self.post_goal(self.edit + "?" + query, "2")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(urlsplit(response.url).path, self.url)
        self.assertEqual(urlsplit(response.url).netloc, "")
        self.assertNotIn("outside.invalid", response.url)

    def test_closed_week_edit_still_requires_an_authorized_administrator(self):
        self.supplier.owner = self.operator
        self.supplier.save()
        self.client.force_login(self.operator)
        panel = self.client.get(self.url, self.parameters())
        self.assertEqual(panel.status_code, 200)
        self.assertNotContains(panel, "Editar meta de")
        self.assertNotContains(panel, "Cadastrar metas")
        self.assertNotEqual(
            self.client.post(
                self.edit + "?semana=2026-12-14", {"weekly_goal": "2"}
            ).status_code,
            200,
        )
        with self.assertRaises(PermissionDenied):
            set_weekly_goal(
                actor=self.operator,
                technician=self.ana,
                plates=2,
                valid_from=fixtures.WEEK,
            )
        self.assertFalse(TechnicianWeeklyGoal.objects.exists())
