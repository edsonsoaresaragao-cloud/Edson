from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from vehicles.filtering import compatible_options, format_tax_id
from . import test_technician_filters as fixtures


class FilterInheritanceTests(TestCase):
    supplier = fixtures.TechnicianFilterTests.supplier
    episode = fixtures.TechnicianFilterTests.episode

    def setUp(self):
        fixtures.TechnicianFilterTests.setUp(self)

    def choices(self, response, field):
        data = response.context["filter_data"]
        return {
            item["value"] for item in compatible_options(data, data["selected"], field)
        }

    def test_segment_limits_all_descendants_and_remains_a_transversal_choice(self):
        for url in ["/", "/veiculos/"]:
            response = self.client.get(url, {"segmento": "RAC"})
            self.assertEqual(self.choices(response, "regiao"), {str(self.south.pk)})
            self.assertEqual(self.choices(response, "tecnico"), {fixtures.TECHNICIAN})
            self.assertEqual(
                self.choices(response, "fornecedor"), {self.supplier_a2.tax_id}
            )
            self.assertEqual(self.choices(response, "segmento"), {"GF", "RAC"})

    def test_region_then_technician_restrict_suppliers_using_episode_relationships(
        self,
    ):
        for url in ["/", "/veiculos/"]:
            response = self.client.get(
                url, {"regiao": self.north.pk, "tecnico": fixtures.TECHNICIAN}
            )
            self.assertEqual(
                self.choices(response, "fornecedor"), {self.supplier_a.tax_id}
            )
            self.assertNotIn(
                self.supplier_a2.tax_id, self.choices(response, "fornecedor")
            )
            # The supplier belongs to Norte in the network, but its episode is in Sul.
            response = self.client.get(url, {"regiao": self.south.pk})
            self.assertEqual(
                self.choices(response, "fornecedor"), {self.supplier_a2.tax_id}
            )

    def test_invalid_or_incompatible_submitted_filters_never_expand_the_results(self):
        invalid = [
            {"regiao": "not-a-region"},
            {"regiao": "9" * 100},
            {"segmento": "UNKNOWN"},
            {"regiao": self.north.pk, "segmento": "RAC"},
            {"regiao": self.south.pk, "tecnico": fixtures.OTHER},
        ]
        for params in invalid:
            for url in ["/", "/veiculos/"]:
                response = self.client.get(url, params)
                self.assertEqual(response.status_code, 200)
                if url == "/":
                    self.assertEqual(response.context["total"], 0)
                else:
                    self.assertEqual(response.context["page"].paginator.count, 0)
            csv = self.client.get(reverse("vehicles:export_csv"), params)
            self.assertEqual(len(csv.content.decode("utf-8-sig").splitlines()), 1)

    def test_supplier_cnpj_identifies_duplicate_names_and_preserves_legacy_text_search(
        self,
    ):
        duplicate = self.supplier("8", self.supplier_a.display_name, self.other)
        self.episode("ZZZ1A23", duplicate)
        tax = format_tax_id(self.supplier_a.tax_id)
        for query, count in [
            (tax, 1),
            (self.supplier_a.tax_id, 1),
            (self.supplier_a.display_name, 2),
        ]:
            for url in ["/", "/veiculos/"]:
                response = self.client.get(url, {"fornecedor": query})
                actual = (
                    response.context["total"]
                    if url == "/"
                    else response.context["page"].paginator.count
                )
                self.assertEqual(actual, count)
        csv = self.client.get(
            reverse("vehicles:export_csv"), {"fornecedor": tax}
        ).content.decode("utf-8-sig")
        self.assertIn("ABC1D23", csv)
        self.assertNotIn("ZZZ1A23", csv)

    def test_relationship_data_never_discloses_other_portfolios(self):
        self.client.force_login(self.owner)
        for url in ["/", "/veiculos/"]:
            response = self.client.get(url)
            data = response.context["filter_data"]
            self.assertEqual(
                {x["value"] for x in data["fields"]["tecnico"]},
                {fixtures.TECHNICIAN, fixtures.LEGACY},
            )
            self.assertNotIn(
                self.supplier_b.tax_id,
                {x["value"] for x in data["fields"]["fornecedor"]},
            )
            self.assertNotContains(response, self.supplier_b.display_name)
            denied = self.client.get(url, {"tecnico": fixtures.OTHER})
            self.assertTrue(denied.context["technician_unavailable"])

    def test_free_supplier_search_ignores_accents_and_case_in_results_and_csv(self):
        for query in ["agata centro", "ÁGATA CENTRO", "ágata centro"]:
            for url in ["/", "/veiculos/"]:
                response = self.client.get(url, {"fornecedor": query})
                count = (
                    response.context["total"]
                    if url == "/"
                    else response.context["page"].paginator.count
                )
                self.assertEqual(count, 1)
            csv = self.client.get(
                reverse("vehicles:export_csv"), {"fornecedor": query}
            ).content.decode("utf-8-sig")
            self.assertIn("ABC1D23", csv)
            self.assertNotIn("DEF2G45", csv)

    def test_graph_and_dropdowns_follow_each_pages_actual_episode_scope(self):
        self.b.closed_at = timezone.now()
        self.b.save()
        missing = self.supplier("9", "Fornecedor fora da base BI", self.other)
        episode = self.episode("YYY1A23", missing)
        episode.bi_present = False
        episode.save()
        suppliers = lambda response: {
            x["value"] for x in response.context["filter_data"]["fields"]["fornecedor"]
        }
        self.assertNotIn(missing.tax_id, suppliers(self.client.get("/")))
        self.assertNotIn(missing.tax_id, suppliers(self.client.get("/veiculos/")))
        self.assertIn(
            missing.tax_id,
            suppliers(self.client.get("/veiculos/", {"finalizada": "1"})),
        )
        self.assertNotIn(
            self.supplier_b.tax_id, suppliers(self.client.get("/veiculos/"))
        )
        self.assertIn(
            self.supplier_b.tax_id,
            suppliers(self.client.get("/veiculos/", {"finalizada": "1"})),
        )
        episode.is_deleted = True
        episode.save()
        self.assertNotIn(missing.tax_id, suppliers(self.client.get("/veiculos/")))

    def test_imported_labels_are_escaped_in_the_serialized_relationship_data(self):
        self.supplier_a.display_name = '</script><img src=x onerror="alert(1)">'
        self.supplier_a.save()
        response = self.client.get("/")
        self.assertNotContains(response, "<img src=x")
        self.assertContains(response, "\\u003C/script\\u003E")

    def test_repeated_episodes_do_not_duplicate_relationships_or_disclose_plate_data(
        self,
    ):
        original = self.client.get("/").context["filter_data"]
        for index in range(15):
            self.episode("BBB" + str(index).zfill(4), self.supplier_a)
        current = self.client.get("/").context["filter_data"]
        self.assertEqual(len(current["links"]), len(original["links"]))
        self.assertNotIn("ABC1D23", str(current))
        self.assertNotIn("SS-ABC1D23", str(current))

    def test_unassigned_technician_keeps_episodes_without_a_supplier_accessible(self):
        response = self.client.get("/", {"tecnico": "Sem responsável"})
        self.assertEqual(response.context["total"], 1)
        self.assertEqual(self.choices(response, "fornecedor"), set())
        monitor = self.client.get("/veiculos/", {"tecnico": "Sem responsável"})
        self.assertEqual(monitor.context["page"].paginator.count, 1)
