import csv
from datetime import timedelta
from io import StringIO
from urllib.parse import parse_qs, urlencode, urlsplit

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from tracking.models import DailySnapshot, Episode
from vehicles.filtering import compatible_options, filter_selections, format_tax_id
from . import test_technician_filters as fixtures
from .test_technician_filters import LinkCollector


class MultiFilterTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode

    def setUp(self):
        fixtures.TechnicianFilterTests.setUp(self)
        self.subscription = self.episode(
            "ASG0001", self.supplier_b, region=self.south, segment="MEOO"
        )
        self.south_gf = self.episode("SUL0001", self.supplier_a, region=self.south)

    def query(self, route, values):
        return reverse(route) + "?" + urlencode(values, doseq=True)

    def get(self, route, values):
        response = self.client.get(self.query(route, values))
        self.assertEqual(response.status_code, 200)
        return response

    def plates(self, response):
        return {episode.vehicle.plate for episode in response.context["page"]}

    def both(self, **changes):
        return {
            "regiao": [str(self.north.pk), str(self.south.pk)],
            "tecnico": [fixtures.TECHNICIAN, fixtures.OTHER],
            "fornecedor": [
                self.supplier_a.tax_id,
                self.supplier_a2.tax_id,
                self.supplier_b.tax_id,
            ],
            "segmento": ["GF", "RAC"],
            **changes,
        }

    def test_repeated_parameters_use_union_within_fields_and_intersection_between_fields(
        self,
    ):
        values = self.both()
        monitoring = self.get("vehicles:list", values)
        self.assertEqual(
            self.plates(monitoring), {"ABC1D23", "SUL0001", "DEF2G45", "GHI3J67"}
        )
        dashboard = self.get("dashboard", values)
        self.assertEqual(dashboard.context["total"], 4)
        self.assertEqual(
            dashboard.context["selected_filters"]["regiao"], values["regiao"]
        )
        narrowed = self.get(
            "vehicles:list",
            self.both(
                segmento=["GF", "MEOO"],
                fornecedor=[self.supplier_a.tax_id, self.supplier_a2.tax_id],
            ),
        )
        self.assertEqual(self.plates(narrowed), {"ABC1D23", "SUL0001"})

    def test_several_regions_and_segments_keep_relationship_options_compatible(self):
        response = self.get("dashboard", self.both(segmento=["GF", "MEOO"]))
        data = response.context["filter_data"]
        choices = compatible_options(data, data["selected"], "fornecedor")
        self.assertEqual(
            {item["value"] for item in choices},
            {self.supplier_a.tax_id, self.supplier_b.tax_id},
        )
        for key in ("regiao", "tecnico", "fornecedor", "segmento"):
            self.assertIsInstance(data["selected"][key], list)
        self.assertContains(response, 'multiple size="4"', count=4)

    def test_segment_aliases_region_zeroes_and_formatted_cnpjs_are_deduplicated(self):
        values = self.both(
            regiao=[str(self.south.pk), str(self.south.pk).zfill(4)],
            tecnico=[fixtures.OTHER, fixtures.OTHER],
            fornecedor=[self.supplier_b.tax_id, format_tax_id(self.supplier_b.tax_id)],
            segmento=["MEO", "ASSINATURA", "MEOO"],
        )
        response = self.get("vehicles:list", values)
        self.assertEqual(self.plates(response), {"ASG0001"})
        self.assertEqual(
            response.context["selected_filters"],
            {
                "regiao": [str(self.south.pk)],
                "tecnico": [fixtures.OTHER],
                "fornecedor": [self.supplier_b.tax_id],
                "segmento": ["MEOO"],
            },
        )

    def test_invalid_items_never_expand_results_and_valid_items_remain_effective(self):
        values = {
            "regiao": [str(self.south.pk), "invalid", "9" * 100],
            "segmento": ["RAC", "UNKNOWN"],
        }
        self.assertEqual(self.plates(self.get("vehicles:list", values)), {"DEF2G45"})
        for route in ("vehicles:list", "dashboard"):
            response = self.get(route, {"regiao": ["invalid", "9" * 100]})
            count = (
                response.context["total"]
                if route == "dashboard"
                else response.context["page"].paginator.count
            )
            self.assertEqual(count, 0)

    def test_multiple_supplier_searches_keep_accents_commas_and_exact_cnpjs(self):
        duplicate = self.supplier(
            "8", self.supplier_a.display_name + ", Matriz", self.other
        )
        self.episode("ZZZ0001", duplicate)
        exact = self.get(
            "vehicles:list",
            {"fornecedor": [self.supplier_a.tax_id, self.supplier_a2.tax_id]},
        )
        self.assertEqual(self.plates(exact), {"ABC1D23", "SUL0001", "DEF2G45"})
        text = self.get(
            "vehicles:list",
            {"fornecedor": ["agata centro, matriz", self.supplier_a2.tax_id]},
        )
        self.assertEqual(self.plates(text), {"ZZZ0001", "DEF2G45"})

    def test_several_selected_technicians_and_suppliers_do_not_expand_the_portfolio(
        self,
    ):
        self.client.force_login(self.owner)
        values = self.both(
            tecnico=[fixtures.TECHNICIAN, fixtures.LEGACY, fixtures.OTHER],
            fornecedor=[
                self.supplier_a.tax_id,
                self.supplier_a2.tax_id,
                self.supplier_b.tax_id,
                self.supplier_legacy.tax_id,
            ],
            segmento=["GF", "RAC", "MEOO"],
        )
        for route in ("vehicles:list", "dashboard"):
            response = self.get(route, values)
            self.assertNotContains(response, self.supplier_b.display_name)
            if route == "vehicles:list":
                self.assertEqual(
                    self.plates(response), {"ABC1D23", "SUL0001", "DEF2G45", "JKL4M89"}
                )
            else:
                self.assertEqual(response.context["total"], 4)
            self.assertNotIn(
                self.supplier_b.tax_id,
                {
                    item["value"]
                    for item in response.context["filter_data"]["fields"]["fornecedor"]
                },
            )

    def test_csv_and_supplier_counts_use_all_selections(self):
        duplicate = Episode.objects.get(pk=self.a1.pk)
        duplicate.pk = None
        duplicate.service_order = "SS-DUPLICADA"
        duplicate.save()
        values = self.both(segmento=["GF", "RAC", "MEOO"])
        response = self.get("vehicles:list", values)
        self.assertEqual(response.context["filtered_plate_count"], 5)
        self.assertEqual(
            response.context["filtered_segment_counts"],
            {"RAC": 1, "GF": 3, "ASSINATURA": 1},
        )
        exported = self.get("vehicles:export_csv", values)
        rows = list(csv.DictReader(StringIO(exported.content.decode("utf-8-sig"))))
        self.assertEqual(
            {row["Placa"] for row in rows},
            {"ABC1D23", "SUL0001", "DEF2G45", "GHI3J67", "ASG0001"},
        )
        self.assertEqual(len(rows), 6)

    def seed_history(self):
        DailySnapshot.objects.all().delete()
        departed = self.episode("OUT0001", self.supplier_a)
        departed.bi_present = False
        departed.save()
        for segment in ("GF", "RAC", "MEOO"):
            current = list(
                Episode.objects.filter(
                    bi_present=True, closed_at=None, vehicle__segment=segment
                ).values_list(
                    "vehicle__plate", "service_order", "region_id", "supplier_id"
                )
            )
            before = current
            if segment == "GF":
                before = [item for item in current if item[0] != "SUL0001"] + [
                    (
                        departed.vehicle.plate,
                        departed.service_order,
                        departed.region_id,
                        departed.supplier_id,
                    )
                ]
            for days, records in ((1, before), (0, current)):
                base = DailySnapshot.objects.create(
                    segment=segment,
                    snapshot_date=timezone.localdate() - timedelta(days=days),
                    stock=len(records),
                    attribution_captured=True,
                )
                for plate, order, region, supplier in records:
                    base.items.create(
                        plate=plate,
                        service_order=order,
                        region_id=region,
                        supplier_id=supplier,
                    )

    def test_history_combines_all_selected_source_segments_and_counts_unique_plates(
        self,
    ):
        self.seed_history()
        response = self.get(
            "dashboard", self.both(segmento=["GF", "RAC", "ASSINATURA"])
        )
        self.assertEqual(response.context["total"], 5)
        self.assertEqual(response.context["previous_stock"], 5)
        self.assertEqual(response.context["new"], 1)
        self.assertEqual(response.context["finished"], 1)
        self.assertEqual(response.context["net"], 0)
        self.assertEqual(
            {base["segment"] for base in response.context["history_bases"]},
            {"GF", "RAC", "MEOO"},
        )

    def test_unselected_incomplete_history_does_not_disable_other_selected_segments(
        self,
    ):
        self.seed_history()
        DailySnapshot.objects.filter(
            segment="MEOO", snapshot_date__lt=timezone.localdate()
        ).delete()
        self.assertEqual(
            self.get("dashboard", self.both()).context["previous_stock"], 4
        )
        self.assertIsNone(
            self.get("dashboard", self.both(segmento=["GF", "MEOO"])).context[
                "previous_stock"
            ]
        )

    def test_deliveries_preserve_selection_lists_and_do_not_duplicate_a_plate(self):
        from tracking.deliveries import confirm_delivery
        for episode in Episode.objects.filter(closed_at__isnull=True):
            confirm_delivery(episode=episode, user=self.admin, comment="Entrega sintética confirmada.")
        response = self.get("vehicles:deliveries", self.both())
        self.assertEqual(
            self.plates(response), {"ABC1D23", "SUL0001", "DEF2G45", "GHI3J67"}
        )
        self.assertEqual(response.context["delivery_counts"]["total"], 4)
        links = LinkCollector(response.content.decode()).links
        back = next(
            link
            for link in links
            if urlsplit(link).path == reverse("vehicles:list")
            and "regiao" in parse_qs(urlsplit(link).query)
        )
        for key, expected in self.both().items():
            self.assertEqual(parse_qs(urlsplit(back).query)[key], expected)

    def test_sort_pagination_history_update_and_return_keep_every_repeated_parameter(
        self,
    ):
        for index in range(26):
            self.episode(f"MUL{index:04d}", self.supplier_a)
        values = self.both(segmento=["GF", "MEOO"], ordem="fornecedor_az", page="2")
        response = self.get("vehicles:list", values)
        self.assertEqual(response.context["page"].number, 2)
        episode = response.context["page"][0]
        links = LinkCollector(response.content.decode()).links
        detail = next(
            link
            for link in links
            if urlsplit(link).path == reverse("tracking:detail", args=[episode.pk])
        )
        source = response.wsgi_request.get_full_path()
        self.assertEqual(parse_qs(urlsplit(detail).query)["return_to"], [source])
        previous = next(
            link for link in links if link.startswith("?") and "page=" in link
        )
        for key in ("regiao", "tecnico", "fornecedor", "segmento"):
            self.assertEqual(parse_qs(urlsplit(previous).query)[key], values[key])
        saved = self.client.post(
            reverse("tracking:quick_update", args=[episode.pk]),
            {
                "comment": "Atualização após filtros múltiplos",
                "status": self.status.pk,
                "next_action_at": (timezone.localtime() + timedelta(days=1)).strftime(
                    "%Y-%m-%dT%H:%M"
                ),
                "return_to": source,
            },
        )
        self.assertEqual(saved.status_code, 302)
        history = self.client.get(saved["Location"])
        self.assertIn(source, LinkCollector(history.content.decode()).links)
        self.assertEqual(
            history.context["updates"][0].comment, "Atualização após filtros múltiplos"
        )

    def test_productivity_and_nps_follow_the_same_combined_portfolio(self):
        response = self.get("dashboard", self.both(tab="prod"))
        self.assertEqual(
            {row["name"]: row["plates"] for row in response.context["by_owner"]},
            {fixtures.TECHNICIAN: 3, fixtures.OTHER: 1},
        )
        self.assertEqual(response.context["active_tab"], "prod")
        names = {row["supplier__display_name"] for row in response.context["nps_rows"]}
        self.assertTrue(
            names
            <= {
                self.supplier_a.display_name,
                self.supplier_a2.display_name,
                self.supplier_b.display_name,
            }
        )

    def test_supplier_board_supports_multiple_regions_and_activity_branches(self):
        for supplier, branch in (
            (self.supplier_a, "Mecânica"),
            (self.supplier_a2, "Funilaria/Pintura"),
            (self.supplier_b, "Chaveiro"),
        ):
            supplier.activity_branch = branch
            supplier.save()
        values = {
            "regiao": [str(self.north.pk), str(self.south.pk)],
            "ramo": ["Mecânica", "Funilaria/Pintura"],
        }
        response = self.get("suppliers:board", values)
        self.assertEqual(response.context["total_plates"], 3)
        self.assertEqual(
            set(response.context["selected_branches"]),
            {"oficina mecanica", "funilaria/pintura"},
        )
        self.assertEqual(len(response.context["region_groups"]), 2)
        monitoring = self.get("vehicles:list", self.both())
        link = next(
            link
            for link in LinkCollector(monitoring.content.decode()).links
            if urlsplit(link).path == reverse("suppliers:board")
            and "regiao" in parse_qs(urlsplit(link).query)
        )
        self.assertEqual(
            parse_qs(urlsplit(link).query)["regiao"], self.both()["regiao"]
        )

    def test_blank_values_mean_unfiltered_and_lists_are_supported_for_internal_calls(
        self,
    ):
        self.assertEqual(filter_selections({"regiao": ["", "  "]})["regiao"], [])
        self.assertEqual(
            self.get("dashboard", {"regiao": [""], "segmento": [""]}).context["total"],
            8,
        )
