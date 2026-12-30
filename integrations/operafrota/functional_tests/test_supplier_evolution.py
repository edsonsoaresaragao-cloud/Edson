from datetime import date, datetime, time, timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from tracking.models import DailySnapshot, FirstDailySnapshot, Episode
from imports_app.models import ImportJob
from vehicles.models import Region, Supplier
from . import test_technician_filters as fixtures
from .test_technician_filters import LinkCollector


class SupplierEvolutionTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode

    def setUp(self):
        self.clock = self.enterContext(
            patch(
                "django.utils.timezone.now",
                return_value=timezone.make_aware(datetime(2027, 1, 6, 12)),
            )
        )
        fixtures.TechnicianFilterTests.setUp(self)
        DailySnapshot.objects.all().delete()
        FirstDailySnapshot.objects.all().delete()
        self.new = self.episode("NOV0001", self.supplier_a)
        self.today = date(2026, 12, 26)

    def row(self, episode, **changes):
        return {
            "plate": episode.vehicle.plate,
            "service_order": episode.service_order,
            "region_id": episode.region_id,
            "supplier_id": episode.supplier_id,
            **changes,
        }

    def base(self, day, rows=(), segment="GF", **changes):
        rows = list(rows)
        day = date.fromisoformat(day)
        moment = timezone.make_aware(datetime.combine(day, time(8)))
        source, _ = ImportJob.objects.get_or_create(
            user=self.admin,
            segment="RAC" if segment == "RAC" else "GF",
            state=ImportJob.State.DONE,
            confirmed_at=moment,
            defaults={
                "original_name": "primeira-base-sintetica.xlsx",
                "stored_file": "fixture-first.xlsx",
                "summary": {"segments": []},
            },
        )
        if segment not in source.summary["segments"]:
            source.summary["segments"].append(segment)
            source.save(update_fields=["summary"])
        base = FirstDailySnapshot.objects.create(
            snapshot_date=day,
            source=source,
            segment=segment,
            stock=changes.pop("stock", len(rows)),
            attribution_captured=changes.pop("attribution_captured", True),
            **changes,
        )
        for row in rows:
            base.items.create(**row)
        return base

    def report(self, **values):
        params = {"semana": "2026-12-21", "mes": "2026-12", "segmento": "GF", **values}
        with patch("suppliers.evolution.timezone.localdate", return_value=self.today):
            response = self.client.get(
                reverse("suppliers:evolution") + "?" + urlencode(params, doseq=True)
            )
        self.assertEqual(response.status_code, 200)
        return response

    def week(self):
        a, new = self.row(self.a1), self.row(self.new)
        for day, rows in (
            (20, [a]),
            (21, [a, new]),
            (22, [new]),
            (23, []),
            (24, [new]),
            (25, [new]),
            (26, []),
        ):
            self.base(f"2026-12-{day}", rows)

    def test_daily_weekly_and_footer_totals_sum_observed_movements(self):
        self.week()
        response = self.report()
        week = response.context["week"]
        self.assertEqual((week["added"], week["removed"], week["net"]), (1, 3, -2))
        self.assertEqual((week["known"], week["elapsed"]), (5, 5))
        self.assertTrue(week["partial"])
        self.assertEqual(
            [(day["added"], day["removed"]) for day in week["days"]],
            [(0, 1), (0, 1), (1, 0), (0, 0), (0, 1), (None, None), (None, None)],
        )
        row = next(
            row
            for row in response.context["weekly_page"]
            if row["supplier"] == self.supplier_a
        )
        self.assertEqual((row["added"], row["removed"]), (1, 3))
        self.assertContains(response, "Total da semana")
        self.assertContains(response, "Todos os fornecedores e páginas")

    def test_multiple_ss_and_replacement_of_ss_do_not_create_a_plate_movement(self):
        duplicate = Episode.objects.get(pk=self.a1.pk)
        duplicate.pk = None
        duplicate.service_order = "OUTRA-SS"
        duplicate.save()
        self.base("2026-12-20", [self.row(self.a1)])
        self.base("2026-12-21", [self.row(duplicate), self.row(self.a1)])
        self.base("2026-12-22", [self.row(duplicate)])
        week = self.report().context["week"]
        self.assertEqual((week["added"], week["removed"]), (0, 0))

    def test_supplier_transfer_is_one_delivery_and_one_receipt(self):
        self.base("2026-12-21", [self.row(self.a1)])
        self.base("2026-12-22", [self.row(self.a1, supplier_id=self.supplier_b.pk)])
        response = self.report()
        rows = {
            row["supplier"].pk: row
            for row in response.context["weekly_page"]
            if row["supplier"]
        }
        self.assertEqual(
            (rows[self.supplier_a.pk]["added"], rows[self.supplier_a.pk]["removed"]),
            (0, 1),
        )
        self.assertEqual(
            (rows[self.supplier_b.pk]["added"], rows[self.supplier_b.pk]["removed"]),
            (1, 0),
        )
        self.assertEqual(response.context["week"]["added"], 1)
        self.assertEqual(response.context["week"]["removed"], 1)

    def test_union_of_segments_does_not_count_a_segment_transfer(self):
        for day in (21, 22):
            for segment in ("GF", "RAC", "MEOO"):
                rows = (
                    [self.row(self.a1)]
                    if (day, segment) in {(21, "GF"), (22, "RAC")}
                    else []
                )
                self.base(f"2026-12-{day}", rows, segment)
        response = self.report(segmento=["GF", "RAC", "ASSINATURA"])
        self.assertEqual(
            (response.context["week"]["added"], response.context["week"]["removed"]),
            (0, 0),
        )

    def test_sources_on_different_dates_are_unavailable_instead_of_added_together(self):
        self.base("2026-12-21", [self.row(self.a1)])
        self.base("2026-12-21", [], "RAC")
        self.base("2026-12-22", [self.row(self.a1), self.row(self.new)])
        self.base("2026-12-23", [], "RAC")
        both = self.report(segmento=["GF", "RAC"]).context["week"]
        self.assertIsNone(both["added"])
        self.assertEqual(both["known"], 0)
        self.assertEqual(self.report().context["week"]["added"], 1)

    def test_incomplete_base_breaks_the_comparison_without_inventing_zero(self):
        self.base("2026-12-21", [self.row(self.a1)])
        self.base("2026-12-22", [self.row(self.new)], stock=2)
        self.base("2026-12-23", [])
        self.base("2026-12-24", [])
        week = self.report().context["week"]
        self.assertIsNone(week["days"][0]["added"])
        self.assertIsNone(week["days"][1]["added"])
        self.assertEqual((week["days"][2]["added"], week["days"][2]["removed"]), (0, 0))

    def test_consecutive_empty_bases_are_real_zero_and_the_last_base_waits(
        self,
    ):
        self.base("2026-12-21", [])
        self.base("2026-12-22", [])
        week = self.report().context["week"]
        self.assertEqual(week["days"][0]["added"], 0)
        self.assertIsNone(week["days"][1]["added"])
        self.assertEqual(week["known"], 1)

    def test_gaps_are_not_bridged_and_only_consecutive_days_are_compared(self):
        self.base("2026-12-18", [self.row(self.a1)])
        self.base("2026-12-22", [self.row(self.new)])
        self.base("2026-12-23", [self.row(self.new)])
        week = self.report().context["week"]
        self.assertFalse(week["days"][0]["available"])
        self.assertIsNone(week["days"][2]["baseline"])
        self.assertIn("dia seguinte", week["days"][2]["reason"])
        self.assertEqual(week["days"][1]["baseline"], date(2026, 12, 22))
        self.assertEqual(week["days"][1]["comparison_date"], date(2026, 12, 23))
        self.assertEqual((week["added"], week["removed"]), (0, 0))

    def test_monthly_history_and_previous_month_use_their_own_saved_daily_bases(self):
        a, new = self.row(self.a1), self.row(self.new)
        self.base("2026-10-31", [a])
        self.base("2026-11-01", [a, new])
        self.base("2026-11-02", [a])
        self.base("2026-11-30", [a])
        self.week()
        response = self.report()
        self.assertEqual(
            (response.context["month"]["added"], response.context["month"]["removed"]),
            (2, 3),
        )
        previous = response.context["previous_month"]
        self.assertEqual((previous["added"], previous["removed"]), (0, 1))
        self.assertEqual(previous["start"], date(2026, 11, 1))
        self.assertEqual(len(response.context["month_rows"]), 31)

    def test_month_weeks_use_the_selected_month_and_sum_its_observed_movements(self):
        a, new = self.row(self.a1), self.row(self.new)
        for day, rows in (
            ("2026-09-30", [a]),
            ("2026-10-01", [a, new]),
            ("2026-10-02", [a]),
            ("2026-10-04", [a]),
            ("2026-10-05", [new]),
            ("2026-10-06", [new]),
            ("2026-10-18", []),
            ("2026-10-19", [a]),
            ("2026-10-20", []),
            ("2026-10-25", []),
            ("2026-10-26", [a]),
            ("2026-10-31", [new]),
            ("2026-11-01", []),
        ):
            self.base(day, rows)
        response = self.report(mes="2026-10")
        weeks = response.context["month_weeks"]
        self.assertEqual([week["number"] for week in weeks], [1, 2, 3, 4, 5])
        self.assertEqual(
            [(week["start"].day, week["end"].day) for week in weeks],
            [(1, 4), (5, 11), (12, 18), (19, 25), (26, 31)],
        )
        self.assertEqual(
            [(week["added"], week["removed"]) for week in weeks],
            [(1, 2), (0, 0), (1, 0), (1, 1), (0, 1)],
        )
        self.assertEqual(sum(week["added"] or 0 for week in weeks), 3)
        self.assertEqual(sum(week["removed"] or 0 for week in weeks), 4)
        self.assertEqual(
            (response.context["month"]["added"], response.context["month"]["removed"]),
            (3, 4),
        )
        self.assertIsNone(response.context["week"]["added"])
        html = response.content.decode()
        self.assertLess(
            html.index("data-month-weeks>"), html.index('id="evolution-month-title"')
        )

    def test_month_week_totals_respect_supplier_filter_and_authorized_portfolio(self):
        a, new, private = self.row(self.a1), self.row(self.new), self.row(self.b)
        self.base("2026-11-30", [a, private])
        self.base("2026-12-01", [a, new, private])
        self.base("2026-12-02", [new])
        admin = self.report().context["month_weeks"][0]
        self.assertEqual((admin["added"], admin["removed"]), (0, 2))
        filtered = self.report(fornecedor=self.supplier_b.tax_id).context[
            "month_weeks"
        ][0]
        self.assertEqual((filtered["added"], filtered["removed"]), (0, 1))
        self.client.force_login(self.owner)
        restricted = self.report().context["month_weeks"][0]
        self.assertEqual((restricted["added"], restricted["removed"]), (0, 1))

    def test_month_weeks_keep_zero_missing_partial_and_future_states_separate(self):
        self.base("2026-12-13", [])
        self.base("2026-12-14", [])
        self.week()
        response = self.report()
        weeks = response.context["month_weeks"]
        self.assertIsNone(weeks[0]["added"])
        self.assertEqual(
            (weeks[1]["added"], weeks[1]["removed"], weeks[1]["known"]), (0, 0, 1)
        )
        self.assertEqual((weeks[2]["added"], weeks[2]["removed"]), (1, 0))
        self.assertEqual(
            (weeks[3]["added"], weeks[3]["removed"], weeks[3]["net"]), (1, 3, -2)
        )
        self.assertEqual((weeks[3]["known"], weeks[3]["elapsed"]), (5, 5))
        self.assertTrue(weeks[3]["partial"])
        self.assertEqual((weeks[4]["known"], weeks[4]["elapsed"]), (0, 0))
        self.assertIsNone(weeks[4]["added"])
        self.assertContains(response, "Aguardando fechamento")
        self.assertContains(response, "data-month-week-added>0<")

    def test_month_week_calendar_covers_short_leap_and_six_week_months(self):
        for month, count, end in (
            ("2021-02", 4, 28),
            ("2024-02", 5, 29),
            ("2026-03", 6, 31),
        ):
            with self.subTest(month=month):
                weeks = self.report(mes=month).context["month_weeks"]
                self.assertEqual(len(weeks), count)
                self.assertEqual(weeks[0]["start"].isoformat(), month + "-01")
                self.assertEqual(weeks[-1]["end"].isoformat(), f"{month}-{end}")
                for before, after in zip(weeks, weeks[1:]):
                    self.assertEqual(before["end"] + timedelta(days=1), after["start"])
                    self.assertEqual(before["end"].weekday(), 6)
                    self.assertEqual(after["start"].weekday(), 0)

    def test_leap_month_and_previous_year_are_valid_calendar_periods(self):
        self.today = date(2027, 1, 5)
        response = self.report(semana="2027-01-05", mes="2027-01")
        self.assertEqual(response.context["week"]["start"], date(2027, 1, 4))
        self.assertEqual(response.context["previous_month"]["start"], date(2026, 12, 1))
        response = self.report(semana="2024-02-29", mes="2024-02")
        self.assertEqual(len(response.context["month"]["days"]), 29)
        response = self.report(semana="0001-01-01", mes="0002-01")
        self.assertEqual(len(response.context["week"]["days"]), 7)
        self.assertIsNone(response.context["week"]["days"][0]["baseline"])
        self.assertEqual(len(response.context["previous_month"]["days"]), 31)

    def test_multiple_filters_and_free_supplier_names_keep_union_and_intersection(self):
        self.supplier_a.display_name = "Oficina Ágata, Matriz"
        self.supplier_a.save()
        self.base("2026-12-21", [self.row(self.a1), self.row(self.b)])
        self.base("2026-12-22", [self.row(self.new), self.row(self.b)])
        response = self.report(
            regiao=[str(self.north.pk), str(self.south.pk)],
            tecnico=[fixtures.TECHNICIAN, fixtures.OTHER],
            fornecedor=["agata, matriz", self.supplier_b.tax_id],
            segmento=["GF", "ASSINATURA"],
        )
        # ASSINATURA has no source, so choosing it explicitly keeps the day unavailable.
        self.assertIsNone(response.context["week"]["added"])
        response = self.report(
            regiao=[str(self.north.pk), str(self.south.pk)],
            tecnico=[fixtures.TECHNICIAN, fixtures.OTHER],
            fornecedor=["agata, matriz", self.supplier_b.tax_id],
        )
        self.assertEqual(
            (response.context["week"]["added"], response.context["week"]["removed"]),
            (1, 1),
        )
        self.assertEqual(len(response.context["filter_data"]["selected"]["regiao"]), 2)
        narrowed = self.report(
            regiao=str(self.south.pk), fornecedor=self.supplier_a.tax_id
        )
        self.assertEqual(
            (narrowed.context["week"]["added"], narrowed.context["week"]["removed"]),
            (0, 0),
        )

    def test_current_portfolio_excludes_private_supplier_and_deleted_plate_history(
        self,
    ):
        self.base("2026-12-21", [self.row(self.a1), self.row(self.b)])
        self.base("2026-12-22", [self.row(self.new)])
        self.client.force_login(self.owner)
        response = self.report()
        self.assertNotContains(response, self.supplier_b.display_name)
        self.assertEqual(
            (response.context["week"]["added"], response.context["week"]["removed"]),
            (1, 1),
        )
        self.a1.is_deleted = True
        self.a1.save()
        self.assertEqual(self.report().context["week"]["removed"], 0)

    def test_closed_absent_plate_is_preserved_in_deliveries_and_supplier_options(self):
        self.a1.closed_at = timezone.now()
        self.a1.bi_present = False
        self.a1.save()
        self.base("2026-12-21", [self.row(self.a1)])
        self.base("2026-12-22", [])
        response = self.report(fornecedor=self.supplier_a.tax_id)
        self.assertEqual(response.context["week"]["removed"], 1)
        self.assertIn(
            self.supplier_a.tax_id,
            {
                item["value"]
                for item in response.context["filter_data"]["fields"]["fornecedor"]
            },
        )

    def test_nde12_uses_one_rac_reference_for_both_sides_without_mutating_sources(self):
        self.north.code = "NDE3"
        self.north.save()
        self.south.code = "NDE12"
        self.south.save()
        nde2 = Region.objects.create(code="NDE2", name="NDE2")
        for day, region in ((21, nde2), (22, self.north)):
            self.base(f"2026-12-{day}", [self.row(self.a1, region_id=region.pk)], "RAC")
            self.base(f"2026-12-{day}", [self.row(self.a1, region_id=self.south.pk)])
        before = list(FirstDailySnapshot.objects.values())
        response = self.report(regiao=str(self.north.pk))
        self.assertEqual(
            (response.context["week"]["added"], response.context["week"]["removed"]),
            (0, 0),
        )
        self.assertEqual(list(FirstDailySnapshot.objects.values()), before)
        self.assertContains(response, "NDE3")

    def test_ambiguous_nde12_reference_remains_in_nde12(self):
        self.north.code = "NDE3"
        self.north.save()
        self.south.code = "NDE12"
        self.south.save()
        nde2 = Region.objects.create(code="NDE2", name="NDE2")
        self.base(
            "2026-12-22",
            [self.row(self.a1), self.row(self.new, region_id=nde2.pk)],
            "RAC",
        )
        self.base("2026-12-21", [])
        self.base("2026-12-22", [self.row(self.a1, region_id=self.south.pk)])
        self.assertEqual(
            self.report(regiao=str(self.north.pk)).context["week"]["added"], 0
        )
        self.assertEqual(
            self.report(regiao=str(self.south.pk)).context["week"]["added"], 1
        )

    def test_pagination_preserves_all_filters_while_totals_cover_all_pages(self):
        rows, taxes = [], []
        for index in range(26):
            supplier = Supplier.objects.create(
                tax_id=f"{100 + index:014d}",
                display_name=f"Fornecedor {index:02d}",
                legal_name=f"Fornecedor {index:02d}",
                owner=self.owner,
            )
            taxes.append(supplier.tax_id)
            rows.append(self.row(self.episode(f"PAG{index:04d}", supplier)))
        self.base("2026-12-21", [])
        self.base("2026-12-22", rows)
        values = {
            "regiao": [str(self.north.pk), str(self.south.pk)],
            "tecnico": [fixtures.TECHNICIAN],
            "fornecedor": taxes,
            "segmento": ["GF"],
            "page": 2,
        }
        response = self.report(**values)
        self.assertEqual(response.context["weekly_page"].number, 2)
        self.assertEqual(len(response.context["weekly_page"]), 1)
        self.assertEqual(response.context["week"]["added"], 26)
        link = next(
            link
            for link in LinkCollector(response.content.decode()).links
            if link.startswith("?") and "page=1" in link
        )
        query = parse_qs(urlsplit(link).query)
        for key in ("regiao", "tecnico", "fornecedor", "segmento"):
            self.assertEqual(query[key], values[key])
        self.assertEqual(query["mes"], ["2026-12"])

    def test_invalid_and_future_periods_show_validation_instead_of_a_report(self):
        for values in (
            {"mes": "2026-99"},
            {"semana": "bad"},
            {"semana": "2027-01-04"},
            {"mes": "2027-01"},
        ):
            response = self.report(**values)
            self.assertTrue(response.context["period_form"].errors)
            self.assertNotIn("week", response.context)
            self.assertContains(response, "Corrija o período")

    def test_board_button_inherits_multiple_regions_and_new_page_keeps_navigation(self):
        values = {"regiao": [str(self.north.pk), str(self.south.pk)]}
        response = self.client.get(
            reverse("suppliers:board") + "?" + urlencode(values, doseq=True)
        )
        link = next(
            link
            for link in LinkCollector(response.content.decode()).links
            if urlsplit(link).path == reverse("suppliers:evolution")
        )
        self.assertEqual(parse_qs(urlsplit(link).query), values)
        response = self.report()
        self.assertTrue(response.context["supplier_board_section"])
        self.assertContains(response, "Evolução dos fornecedores")

    def test_page_requires_existing_operation_permissions(self):
        self.client.force_login(self.owner)
        self.owner.user_permissions.clear()
        response = self.client.get(reverse("suppliers:evolution"))
        self.assertEqual(response.status_code, 403)

    def test_movement_between_28_and_29_is_reported_on_28_in_chart_and_table(self):
        self.today = date(2026, 12, 30)
        a, private, new = self.row(self.a1), self.row(self.b), self.row(self.new)
        self.base("2026-12-27", [new])
        self.base("2026-12-28", [a, private])
        self.base("2026-12-29", [a, new])
        self.base("2026-12-30", [new])
        response = self.report(semana="2026-12-28")
        week = response.context["week"]
        self.assertEqual(
            [(day["added"], day["removed"]) for day in week["days"]],
            [(1, 1), (0, 1)] + [(None, None)] * 5,
        )
        self.assertEqual(
            (week["added"], week["removed"], week["known"], week["elapsed"]),
            (1, 2, 2, 2),
        )
        self.assertEqual(week["days"][0]["baseline"], date(2026, 12, 28))
        self.assertEqual(week["days"][0]["comparison_date"], date(2026, 12, 29))
        chart = response.context["week_chart"]
        self.assertEqual(chart["labels"][:3], ["28/12", "29/12", "30/12"])
        self.assertEqual(chart["added"], [1, 0, None, None, None, None, None])
        self.assertEqual(chart["removed"], [1, 1, None, None, None, None, None])
        rows = {
            row["supplier"].pk: row
            for row in response.context["weekly_page"]
            if row["supplier"]
        }
        self.assertEqual(
            (
                rows[self.supplier_b.pk]["days"][0]["added"],
                rows[self.supplier_b.pk]["days"][0]["removed"],
            ),
            (0, 1),
        )
        self.assertEqual(rows[self.supplier_a.pk]["days"][1]["removed"], 1)
        self.assertContains(response, "até 29/12")
        self.assertNotContains(response, "<small>ant.")

    def test_today_waits_for_tomorrow_and_a_future_source_cannot_close_it_early(self):
        self.today = date(2026, 12, 29)
        self.base("2026-12-28", [self.row(self.a1)])
        self.base("2026-12-29", [self.row(self.new)])
        self.base("2026-12-30", [])
        response = self.report(semana="2026-12-28")
        week = response.context["week"]
        self.assertEqual((week["days"][0]["added"], week["days"][0]["removed"]), (1, 1))
        self.assertFalse(week["days"][1]["available"])
        self.assertIsNone(week["days"][1]["removed"])
        self.assertIn("Aguardando", week["days"][1]["reason"])
        self.assertEqual((week["known"], week["elapsed"]), (1, 1))
        self.assertTrue(week["partial"])

    def test_monday_source_closes_sunday_in_the_previous_week_only(self):
        self.today = date(2026, 12, 30)
        self.base("2026-12-27", [self.row(self.a1)])
        self.base("2026-12-28", [self.row(self.new)])
        self.base("2026-12-29", [self.row(self.new)])
        previous = self.report()
        day = previous.context["week"]["days"][6]
        self.assertEqual(
            (day["date"], day["comparison_date"]),
            (date(2026, 12, 27), date(2026, 12, 28)),
        )
        self.assertEqual((day["added"], day["removed"]), (1, 1))
        current = self.report(semana="2026-12-28")
        self.assertEqual(
            (current.context["week"]["added"], current.context["week"]["removed"]),
            (0, 0),
        )
        self.assertEqual(
            (
                previous.context["month_weeks"][3]["added"],
                previous.context["month_weeks"][3]["removed"],
            ),
            (1, 1),
        )
        self.assertEqual(previous.context["month_weeks"][4]["added"], 0)

    def test_new_year_source_closes_december_without_moving_its_totals_to_january(self):
        self.today = date(2027, 1, 2)
        self.base("2026-12-31", [self.row(self.a1)])
        self.base("2027-01-01", [self.row(self.new)])
        self.base("2027-01-02", [self.row(self.new)])
        december = self.report()
        month = december.context["month"]
        day = month["days"][-1]
        self.assertEqual(
            (day["date"], day["comparison_date"]),
            (date(2026, 12, 31), date(2027, 1, 1)),
        )
        self.assertEqual((month["added"], month["removed"]), (1, 1))
        self.assertEqual(
            (
                december.context["month_weeks"][-1]["added"],
                december.context["month_weeks"][-1]["removed"],
            ),
            (1, 1),
        )
        january = self.report(mes="2027-01")
        self.assertEqual(
            (january.context["month"]["added"], january.context["month"]["removed"]),
            (0, 0),
        )
        self.assertEqual(
            (
                january.context["previous_month"]["added"],
                january.context["previous_month"]["removed"],
            ),
            (1, 1),
        )

    def test_month_opening_source_closes_the_previous_month_last_day(self):
        self.base("2026-11-30", [self.row(self.a1)])
        self.base("2026-12-01", [self.row(self.new)])
        self.base("2026-12-02", [self.row(self.new)])
        response = self.report()
        self.assertEqual(
            (
                response.context["previous_month"]["added"],
                response.context["previous_month"]["removed"],
            ),
            (1, 1),
        )
        self.assertEqual(
            (response.context["month"]["added"], response.context["month"]["removed"]),
            (0, 0),
        )
        self.assertEqual(response.context["month"]["days"][0]["added"], 0)

    def test_missing_next_day_is_not_replaced_by_a_later_source(self):
        self.today = date(2026, 12, 31)
        self.base("2026-12-28", [self.row(self.a1)])
        self.base("2026-12-30", [self.row(self.new)])
        self.base("2026-12-31", [self.row(self.new)])
        week = self.report(semana="2026-12-28").context["week"]
        self.assertFalse(week["days"][0]["available"])
        self.assertIn("dia seguinte", week["days"][0]["reason"])
        self.assertFalse(week["days"][1]["available"])
        self.assertEqual((week["days"][2]["added"], week["days"][2]["removed"]), (0, 0))
        self.assertEqual((week["known"], week["elapsed"]), (1, 3))

    def test_week_ending_today_remains_partial_until_the_next_day_base(self):
        self.today = date(2026, 12, 27)
        self.week()
        self.base("2026-12-27", [])
        week = self.report().context["week"]
        self.assertEqual((week["known"], week["elapsed"]), (6, 6))
        self.assertTrue(week["partial"])
        self.assertFalse(week["days"][-1]["available"])
        self.assertIn("Aguardando", week["days"][-1]["reason"])

    def test_source_confirmed_later_today_does_not_close_yesterday_before_confirmation(
        self,
    ):
        self.today = date(2027, 1, 6)
        self.base("2027-01-05", [self.row(self.a1)])
        closing = self.base("2027-01-06", [self.row(self.new)])
        closing.source.confirmed_at = timezone.make_aware(datetime(2027, 1, 6, 18))
        closing.source.save(update_fields=["confirmed_at"])
        report = self.report(semana="2027-01-04", mes="2027-01")
        self.assertFalse(report.context["week"]["days"][1]["available"])
        self.clock.return_value = timezone.make_aware(datetime(2027, 1, 6, 19))
        report = self.report(semana="2027-01-04", mes="2027-01")
        day = report.context["week"]["days"][1]
        self.assertEqual((day["added"], day["removed"]), (1, 1))
