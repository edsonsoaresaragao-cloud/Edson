from datetime import date
from decimal import Decimal
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.apps import apps
from django.db import connection, IntegrityError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from suppliers.models import (
    NPSImportBatch,
    NPSResponse,
    NPSSnapshot,
    SupplierNPSCatalog,
    SupplierTechnicianReference,
    SupplierVisit,
)
from tracking.models import Episode, Stage, Status
from vehicles.models import Region, Supplier, Vehicle
from . import test_operations as fixtures
from . import test_monitoring_import_sync as bi_fixtures
from .test_technician_filters import LinkCollector

TAX_A = "12345678000199"
TAX_B = "23456789000188"


class SupplierNPSCatalogTests(TestCase):
    excel = fixtures.OperationsTests.excel
    network = fixtures.OperationsTests.network

    def setUp(self):
        fixtures.OperationsTests.setUp(self)
        self.region = Region.objects.create(name="Distrito da rede", code="REDE")
        self.stage = Stage.objects.create(name="Etapa sintética")
        self.status = Status.objects.create(name="Em serviço", stage=self.stage)

    def supplier(self, tax=TAX_A, owner=None):
        return Supplier.objects.create(
            tax_id=tax,
            display_name="Nome vindo da rede",
            legal_name="Cadastro da rede",
            city="Cidade da rede",
            region=self.region,
            owner=owner or self.operator,
            owner_manual=True,
        )

    def row(
        self,
        tax=TAX_A,
        name="Ágata NPS",
        plate="ABC1D23",
        day=date(2026, 6, 1),
        score=10,
        ss="SS1",
    ):
        return [day, score, name, tax, "Resposta sintética", ss, plate]

    def post_nps(self, rows, optional=False, filename="catalogo-nps.xlsx"):
        headers = [
            "Data de Resposta",
            "Nota",
            "Fornecedor",
            "CNPJ Fornecedor",
            "Comentários",
            "SS",
            "Placa",
        ]
        if optional:
            headers += ["DISTRITAL", "Município", "UF", "RESPONSÁVEL DA OFICINA"]
        uploaded = self.excel(headers, rows)
        uploaded.name = filename
        return self.client.post(reverse("operations:nps_import"), {"file": uploaded})

    def listing(self, **params):
        response = self.client.get(reverse("suppliers:list"), params)
        self.assertEqual(response.status_code, 200)
        return response

    def by_tax(self, response):
        return {supplier.tax_id: supplier for supplier in response.context["suppliers"]}

    def episode(self, supplier, plate):
        return Episode.objects.create(
            supplier=supplier,
            vehicle=Vehicle.objects.create(plate=plate, segment="GF"),
            service_order="SS-" + plate,
            region=self.region,
            stage=self.stage,
            status=self.status,
            entry_at=timezone.now(),
            created_by=self.admin,
        )

    def test_latest_file_replaces_list_membership_without_deleting_suppliers_or_history(
        self,
    ):
        original = self.supplier()
        operational_only = self.supplier("34567890000177")
        response = self.post_nps(
            [
                self.row() + ["NPS1", "Fortaleza", "ce", "Responsável NPS"],
                self.row(TAX_B, name="Outro fornecedor NPS", plate="DEF2G45")
                + ["NPS2", "Natal", "RN", "Outro técnico"],
            ],
            optional=True,
        )
        self.assertRedirects(
            response, reverse("suppliers:list"), fetch_redirect_response=False
        )
        self.post_nps(
            [
                self.row(name="Nome novo NPS", day=date(2026, 7, 1))
                + ["NPS3", "Caucaia", "CE", "Nome do arquivo"]
            ],
            optional=True,
        )
        rows = self.by_tax(self.listing())
        self.assertEqual(set(rows), {TAX_A})
        self.assertEqual(rows[TAX_A].pk, original.pk)
        self.assertNotIn(operational_only.tax_id, rows)
        catalog = rows[TAX_A].nps_catalog
        self.assertEqual(
            (
                catalog.display_name,
                catalog.city,
                catalog.state,
                catalog.district,
                catalog.owner_name,
            ),
            ("Nome novo NPS", "Caucaia", "CE", "NPS3", "Nome do arquivo"),
        )
        self.assertEqual(
            SupplierNPSCatalog.objects.get(supplier__tax_id=TAX_B).display_name,
            "Outro fornecedor NPS",
        )
        self.assertTrue(Supplier.objects.filter(tax_id=TAX_B).exists())
        original.refresh_from_db()
        self.assertEqual(original.display_name, "Nome vindo da rede")
        self.assertEqual(original.owner, self.operator)
        self.assertEqual(NPSResponse.objects.count(), 3)

    def test_plate_count_is_distinct_only_within_latest_file_and_not_live_portfolio(
        self,
    ):
        supplier = self.supplier()
        rows = [
            self.row(plate=plate, ss=f"SS{index}")
            for index, plate in enumerate(
                ["abc1d23", "ABC1D23", "ABC-1D23", "DEF2G45", "", "inválida"]
            )
        ]
        self.post_nps(rows)
        self.assertEqual(self.by_tax(self.listing())[TAX_A].nps_plates, 2)
        self.post_nps(
            [
                self.row(day=date(2026, 7, 1)),
                self.row(TAX_B, "Mesmo carro em outro fornecedor"),
            ]
        )
        for index in range(5):
            self.episode(supplier, f"BIO{index:04d}")
        result = self.by_tax(self.listing())
        self.assertEqual(result[TAX_A].nps_plates, 1)
        self.assertEqual(result[TAX_B].nps_plates, 1)
        self.assertEqual(result[TAX_A].latest_nps_responses, 1)
        self.assertEqual(
            NPSResponse.objects.filter(
                supplier=supplier, normalized_plate="ABC1D23"
            ).count(),
            4,
        )

    def test_network_bi_and_visits_do_not_replace_the_nps_catalog_or_plate_count(self):
        supplier = self.supplier()
        self.post_nps(
            [self.row() + ["NPS1", "Caucaia", "CE", "Técnico do NPS"]], optional=True
        )
        before = SupplierNPSCatalog.objects.values().get(supplier=supplier)
        self.client.post(
            reverse("operations:network_import"),
            {
                "file": self.network(
                    [
                        [
                            "NDE",
                            TAX_A,
                            "Nome atualizado pela rede",
                            "Técnico Sintético",
                            "REDE2",
                            "Cidade nova da rede",
                            "RN",
                        ],
                        [
                            "NDE",
                            TAX_B,
                            "Somente rede",
                            "Técnico Sintético",
                            "REDE2",
                            "Outra cidade",
                            "RN",
                        ],
                    ]
                )
            },
        )
        uploaded = bi_fixtures.MonitoringImportSyncTests.upload(
            self,
            [
                [
                    "BIO1A11",
                    "SS-BI",
                    "REDE3",
                    "EM SERVICO",
                    5,
                    "Nome informado no BI",
                    TAX_A,
                    "GF",
                ]
            ],
        )
        bi_fixtures.MonitoringImportSyncTests.confirm(self, uploaded)
        SupplierVisit.objects.create(
            supplier=supplier, visited_at=date(2026, 12, 22), visited_by=self.admin
        )
        rows = self.by_tax(self.listing())
        self.assertEqual(set(rows), {TAX_A})
        self.assertEqual(rows[TAX_A].nps_plates, 1)
        self.assertEqual(rows[TAX_A].last_visit, date(2026, 12, 22))
        self.assertEqual(
            SupplierNPSCatalog.objects.values().get(supplier=supplier), before
        )
        self.assertEqual(self.by_tax(self.listing(q="Nome atualizado pela rede")), {})
        self.assertEqual(set(self.by_tax(self.listing(q="agata"))), {TAX_A})

    def test_missing_optional_columns_clear_old_values_without_network_fallback(self):
        supplier = self.supplier()
        self.post_nps([self.row()])
        catalog = SupplierNPSCatalog.objects.get(supplier=supplier)
        self.assertEqual(
            (catalog.city, catalog.state, catalog.district, catalog.owner_name),
            ("", "", "", ""),
        )
        self.assertEqual(self.by_tax(self.listing(q="Cidade da rede")), {})
        self.post_nps(
            [self.row() + ["NPS1", "Cidade do NPS", "CE", "Nome NPS"]], optional=True
        )
        self.post_nps([self.row(name="Nome NPS sem colunas opcionais")])
        catalog.refresh_from_db()
        self.assertEqual(
            (catalog.city, catalog.state, catalog.district, catalog.owner_name),
            ("", "", "", ""),
        )
        self.assertEqual(self.by_tax(self.listing(q="Cidade do NPS")), {})
        self.post_nps([self.row() + ["NPS1", "", "CE", "Nome NPS"]], optional=True)
        catalog.refresh_from_db()
        self.assertEqual(catalog.city, "")

    def test_reimport_does_not_duplicate_responses_and_refreshes_names_and_choices(
        self,
    ):
        supplier = self.supplier()
        rows = [self.row(plate="ABC-1D23")]
        self.post_nps(rows)
        response = NPSResponse.objects.get()
        source_key = response.source_key
        NPSResponse.objects.update(normalized_plate="")
        rows[0][2] = "Nome novo & <texto literal>"
        self.post_nps(rows, filename="segunda-planilha.xlsx")
        response.refresh_from_db()
        self.assertEqual(NPSResponse.objects.count(), 1)
        self.assertEqual(response.source_key, source_key)
        self.assertEqual(response.normalized_plate, "ABC1D23")
        self.assertEqual(NPSImportBatch.objects.count(), 2)
        self.assertEqual(NPSImportBatch.objects.first().responses.get(), response)
        self.assertEqual(
            SupplierNPSCatalog.objects.get().source_name, "segunda-planilha.xlsx"
        )
        detail = self.client.get(reverse("suppliers:detail", args=[supplier.pk]))
        self.assertContains(detail, "Nome novo &amp; &lt;texto literal&gt;")
        visit = self.client.get(reverse("suppliers:visit_create"))
        self.assertContains(visit, "Nome novo &amp; &lt;texto literal&gt;")
        self.assertNotContains(visit, "Nome vindo da rede")
        self.assertEqual(
            set(self.by_tax(self.listing(q="12.345.678/0001-99"))), {TAX_A}
        )

    def test_legacy_history_requires_reimport_and_remains_accessible_in_details(self):
        supplier = self.supplier()
        supplier.display_name = "CENTRO DE MANUTENÇÃO SINTÉTICO"
        supplier.city = "SALVADOR"
        supplier.state = "BA"
        supplier.save()
        self.region.code = "NDE8"
        self.region.save()
        plates = ["abc1d23", "ABC1D23", "ABC-1D2"]
        for index, plate in enumerate(plates):
            NPSResponse.objects.create(
                supplier=supplier,
                response_date=date(2026, 6, 1),
                score=10,
                plate=plate,
                source_key=f"legacy-{index}",
            )
        migrate = import_module("suppliers.migrations.0003_nps_supplier_catalog")
        migrate.normalize_saved_plates(apps, SimpleNamespace(connection=connection))
        self.assertEqual(
            list(NPSResponse.objects.order_by("pk").values_list("plate", flat=True)),
            plates,
        )
        self.assertEqual(
            set(NPSResponse.objects.values_list("source_key", flat=True)),
            {"legacy-0", "legacy-1", "legacy-2"},
        )
        self.assertFalse(SupplierNPSCatalog.objects.exists())
        result = self.listing()
        self.assertEqual(self.by_tax(result), {})
        self.assertContains(result, "Reimporte a última planilha de NPS")
        self.assertFalse(SupplierNPSCatalog.objects.exists())
        for query in ["manutencao", "NDE8", "tecnico sintetico", "SALVADOR"]:
            self.assertEqual(self.by_tax(self.listing(q=query)), {})
        detail = self.client.get(reverse("suppliers:detail", args=[supplier.pk]))
        self.assertContains(detail, "CENTRO DE MANUTENÇÃO SINTÉTICO")
        self.assertContains(detail, "NDE8")

    def test_partial_nps_identity_inherits_registered_technician_but_keeps_nps_fields(
        self,
    ):
        supplier = self.supplier()
        self.region.code = "NDE12"
        self.region.save()
        self.post_nps([self.row(name="Nome informado no NPS")])
        before = SupplierNPSCatalog.objects.values().get()
        listed = self.by_tax(self.listing())[TAX_A]
        identity = listed.catalog_identity
        self.assertEqual(identity.display_name, "Nome informado no NPS")
        self.assertEqual(identity.district, "")
        reference = SupplierTechnicianReference.objects.get(tax_id=TAX_A)
        self.assertTrue(reference.automatically_linked)
        self.assertEqual(identity.owner_name, reference.technician.name)
        self.assertEqual(identity.city, "")
        self.assertEqual(listed.nps_plates, 1)
        self.assertEqual(set(self.by_tax(self.listing(q="tecnico sintetico"))), {TAX_A})
        for query in ["NDE12", "Cidade da rede"]:
            self.assertEqual(self.by_tax(self.listing(q=query)), {})
        self.assertEqual(self.by_tax(self.listing(q="Nome vindo da rede")), {})
        self.assertEqual(SupplierNPSCatalog.objects.values().get(), before)
        self.post_nps(
            [
                self.row(name="Nome do NPS novo")
                + ["NDE2", "Natal", "RN", "Nome do NPS"]
            ],
            optional=True,
        )
        current = self.by_tax(self.listing())[TAX_A].catalog_identity
        self.assertEqual(
            (current.display_name, current.district, current.owner_name),
            ("Nome do NPS novo", "NDE2", "Nome do NPS"),
        )
        self.assertEqual((current.city, current.state), ("Natal", "RN"))
        self.assertEqual(self.by_tax(self.listing(q="NDE12")), {})
        supplier.refresh_from_db()
        self.assertEqual(supplier.owner, self.operator)

    def test_cnpj_placeholder_in_list_does_not_borrow_registration_but_visit_keeps_name(
        self,
    ):
        supplier = self.supplier()
        supplier.display_name = TAX_A
        supplier.legal_name = "Oficina & <Nome literal>"
        supplier.owner = None
        supplier.owner_source_name = "Responsável importado"
        supplier.save()
        self.post_nps([self.row(name="12.345.678/0001-99")])
        profile = SupplierNPSCatalog.objects.get()
        result = self.listing()
        identity = self.by_tax(result)[TAX_A].catalog_identity
        self.assertEqual(identity.display_name, TAX_A)
        self.assertEqual(identity.district, "")
        self.assertEqual(identity.owner_name, "")
        self.assertNotContains(result, "Oficina &amp; &lt;Nome literal&gt;")
        for query in ["oficina", "responsavel importado"]:
            self.assertEqual(self.by_tax(self.listing(q=query)), {})
        visit = self.client.get(reverse("suppliers:visit_create"))
        self.assertContains(visit, "Oficina &amp; &lt;Nome literal&gt;")
        profile.refresh_from_db()
        self.assertEqual(profile.display_name, "12.345.678/0001-99")

    def test_missing_nps_owner_stays_unidentified_despite_manual_owner_change(
        self,
    ):
        supplier = self.supplier()
        supplier.display_name = supplier.legal_name = TAX_A
        supplier.owner = supplier.region = None
        supplier.city = supplier.state = ""
        supplier.save()
        self.post_nps([self.row(name=TAX_A)])
        result = self.listing()
        identity = self.by_tax(result)[TAX_A].catalog_identity
        self.assertEqual(identity.display_name, TAX_A)
        self.assertEqual((identity.district, identity.owner_name), ("", ""))
        self.assertContains(result, "Sem responsável")
        self.operator.first_name = self.operator.last_name = ""
        self.operator.save()
        supplier.owner = self.operator
        supplier.save()
        self.assertEqual(
            self.by_tax(self.listing())[TAX_A].catalog_identity.owner_name,
            "",
        )
        detail = self.client.get(reverse("suppliers:detail", args=[supplier.pk]))
        self.assertContains(detail, self.operator.username)

    def test_source_names_do_not_grant_portfolio_access(self):
        self.supplier()
        foreign = self.supplier(TAX_B, owner=self.admin)
        self.post_nps(
            [
                self.row() + ["NPS1", "Caucaia", "CE", "Nome de arquivo"],
                self.row(TAX_B, "Fornecedor fora da carteira")
                + ["NPS2", "Natal", "RN", self.operator.get_full_name()],
            ],
            optional=True,
        )
        foreign.refresh_from_db()
        self.assertEqual(foreign.owner, self.admin)
        legacy_foreign = self.supplier("34567890000177", owner=self.admin)
        legacy_foreign.display_name = "Legado de outra carteira"
        legacy_foreign.save()
        NPSResponse.objects.create(
            supplier=legacy_foreign,
            response_date=date(2026, 6, 1),
            score=10,
            source_key="foreign-legacy",
        )
        self.client.force_login(self.operator)
        own = self.listing()
        self.assertEqual(set(self.by_tax(own)), {TAX_A})
        self.assertNotContains(own, TAX_B)
        self.assertNotContains(own, "Fornecedor fora da carteira")
        self.assertEqual(self.by_tax(self.listing(q=TAX_B)), {})
        self.assertEqual(self.by_tax(self.listing(q="Legado de outra carteira")), {})
        self.assertEqual(
            self.client.get(reverse("suppliers:detail", args=[foreign.pk])).status_code,
            404,
        )

    def test_pagination_includes_more_than_500_nps_suppliers_and_preserves_search(self):
        batch = NPSImportBatch.objects.create(source_name="base.xlsx")
        suppliers = Supplier.objects.bulk_create(
            [
                Supplier(
                    tax_id=str(index + 10000).zfill(14),
                    display_name=f"Cadastro operacional {index}",
                    legal_name=f"Cadastro {index}",
                    owner=self.operator,
                )
                for index in range(501)
            ]
        )
        SupplierNPSCatalog.objects.bulk_create(
            [
                SupplierNPSCatalog(
                    supplier=supplier,
                    display_name=f"Rede NPS {index:04d}",
                    source_name="base.xlsx",
                    imported_at=timezone.now(),
                    import_batch=batch,
                    plate_count=1,
                    latest_reference_period=date(2026, 6, 1),
                    latest_nps=100,
                    latest_nps_responses=1,
                )
                for index, supplier in enumerate(suppliers)
            ]
        )
        responses = NPSResponse.objects.bulk_create(
            [
                NPSResponse(
                    supplier=supplier,
                    response_date=date(2026, 6, 1),
                    score=10,
                    plate=f"NPS{index:04d}",
                    normalized_plate=f"NPS{index:04d}",
                    source_key=f"pagination-{index}",
                )
                for index, supplier in enumerate(suppliers)
            ]
        )
        batch.responses.add(*responses)
        first = self.listing(q="Rede NPS")
        last = self.listing(q="Rede NPS", page=11)
        self.assertEqual(first.context["page"].paginator.count, 501)
        self.assertEqual(len(first.context["suppliers"]), 50)
        self.assertEqual(len(last.context["suppliers"]), 1)
        self.assertEqual(
            last.context["suppliers"][0].nps_catalog.display_name, "Rede NPS 0500"
        )
        link = next(
            link
            for link in LinkCollector(first.content.decode()).links
            if "page=2" in link
        )
        self.assertEqual(
            parse_qs(urlsplit(link).query), {"q": ["Rede NPS"], "page": ["2"]}
        )

    def test_failure_or_invalid_rows_cannot_partially_replace_catalog_and_history(self):
        self.supplier()
        self.post_nps([self.row()])
        before = SupplierNPSCatalog.objects.values().get()
        with patch(
            "suppliers.catalog.SupplierNPSCatalog.objects.update_or_create",
            side_effect=IntegrityError("synthetic failure"),
        ):
            failed = self.post_nps([self.row(name="Não aplicar", plate="DEF2G45")])
        self.assertEqual(failed.status_code, 200)
        self.assertContains(failed, "Falha na importacao NPS")
        self.assertEqual(NPSResponse.objects.count(), 1)
        self.assertEqual(NPSSnapshot.objects.get().responses, 1)
        self.assertEqual(SupplierNPSCatalog.objects.values().get(), before)
        self.assertEqual(NPSImportBatch.objects.count(), 1)
        self.assertEqual(NPSImportBatch.objects.get().responses.count(), 1)
        invalid = self.row(name="Inválido", score=8.5)
        response = self.post_nps([invalid])
        self.assertContains(response, "A base anterior foi mantida")
        self.assertEqual(SupplierNPSCatalog.objects.values().get(), before)
        self.assertEqual(NPSImportBatch.objects.count(), 1)

    def test_most_recent_response_in_the_file_supplies_identity_fields(self):
        self.post_nps(
            [
                self.row(name="Nome da resposta mais recente", day=date(2026, 7, 1)),
                self.row(name="Nome antigo na última linha", day=date(2026, 6, 1)),
            ]
        )
        self.assertEqual(
            SupplierNPSCatalog.objects.get().display_name,
            "Nome da resposta mais recente",
        )
        self.post_nps([self.row(name="Correção enviada no novo arquivo")])
        self.assertEqual(
            SupplierNPSCatalog.objects.get().display_name,
            "Correção enviada no novo arquivo",
        )

    def test_latest_month_and_nps_use_only_responses_in_the_latest_file(self):
        supplier = self.supplier()
        common = self.row(day=date(2026, 6, 1))
        self.post_nps(
            [
                common,
                self.row(plate="DEF2G45", day=date(2026, 6, 2), score=0),
                self.row(plate="GHI3J67", day=date(2026, 7, 1)),
            ]
        )
        # The last upload can contain an older month and responses seen before.
        self.post_nps(
            [
                common,
                self.row(plate="JKL4M89", day=date(2026, 6, 3), score=8),
                self.row(plate="MNO5P01", day=date(2026, 6, 4), score=8),
                self.row(plate="PQR6S23", day=date(2026, 5, 1), score=0),
            ]
        )
        listed = self.by_tax(self.listing())[TAX_A]
        self.assertEqual(listed.nps_plates, 4)
        self.assertEqual(listed.latest_nps_responses, 3)
        self.assertEqual(listed.latest_nps, Decimal("33.33"))
        self.assertEqual(listed.nps_catalog.latest_reference_period, date(2026, 6, 1))
        self.assertEqual(NPSImportBatch.objects.first().responses.count(), 4)
        # Global monthly history remains complete for details and dashboards.
        self.assertEqual(NPSResponse.objects.filter(supplier=supplier).count(), 6)
        june = NPSSnapshot.objects.get(
            supplier=supplier, reference_period=date(2026, 6, 1)
        )
        self.assertEqual((june.responses, june.nps), (4, Decimal("0.00")))
        self.assertEqual(
            NPSSnapshot.objects.get(
                supplier=supplier, reference_period=date(2026, 7, 1)
            ).nps,
            Decimal("100.00"),
        )

    def test_duplicate_only_upload_reactivates_its_own_file_not_the_previous_file(self):
        row_a, row_b = self.row(), self.row(TAX_B, "Outro NPS", plate="DEF2G45")
        self.post_nps([row_a, row_a])
        original_batch = NPSImportBatch.objects.first()
        self.assertEqual(original_batch.responses.count(), 1)
        self.post_nps([row_b])
        self.assertEqual(set(self.by_tax(self.listing())), {TAX_B})
        # Even the same filename and zero new responses must replace the list.
        self.post_nps([row_a])
        listed = self.by_tax(self.listing())
        self.assertEqual(set(listed), {TAX_A})
        self.assertEqual(listed[TAX_A].latest_nps_responses, 1)
        self.assertEqual(listed[TAX_A].nps_plates, 1)
        self.assertEqual(NPSResponse.objects.count(), 2)
        self.assertEqual(NPSImportBatch.objects.count(), 3)
        self.assertEqual(
            NPSImportBatch.objects.first().responses.get(),
            original_batch.responses.get(),
        )

    def test_removed_supplier_keeps_visits_manual_owner_history_and_live_episodes(self):
        supplier = self.supplier()
        episode = self.episode(supplier, "BIO1A23")
        visit = SupplierVisit.objects.create(
            supplier=supplier, visited_at=date(2026, 6, 1), visited_by=self.admin
        )
        self.post_nps([self.row()])
        self.post_nps([self.row(TAX_B, "Novo NPS", plate="DEF2G45")])
        self.assertNotIn(TAX_A, self.by_tax(self.listing()))
        supplier.refresh_from_db()
        episode.refresh_from_db()
        visit.refresh_from_db()
        self.assertEqual(supplier.owner, self.operator)
        self.assertTrue(supplier.owner_manual)
        self.assertEqual(episode.supplier_id, supplier.pk)
        self.assertIsNone(episode.closed_at)
        self.assertEqual(visit.supplier_id, supplier.pk)
        self.assertEqual(NPSResponse.objects.filter(supplier=supplier).count(), 1)
        self.assertEqual(NPSSnapshot.objects.get(supplier=supplier).responses, 1)
        self.assertEqual(
            self.client.get(
                reverse("suppliers:detail", args=[supplier.pk])
            ).status_code,
            200,
        )

    def test_empty_or_invalid_header_upload_does_not_replace_the_last_valid_file(self):
        self.post_nps([self.row()])
        batch = NPSImportBatch.objects.get()
        for rows in ([], [self.row(score="nota inválida")]):
            response = self.post_nps(rows)
            self.assertContains(response, "Nenhuma resposta válida")
            self.assertEqual(NPSImportBatch.objects.get(), batch)
            self.assertEqual(set(self.by_tax(self.listing())), {TAX_A})
        response = self.client.post(
            reverse("operations:nps_import"),
            {"file": self.excel(["Cabeçalho incorreto"], [["ignorar"]])},
        )
        self.assertContains(response, "Cabecalho esperado nao encontrado")
        self.assertEqual(NPSImportBatch.objects.get(), batch)

    def test_global_latest_file_never_falls_back_to_an_older_authorized_portfolio(self):
        self.supplier()
        self.supplier(TAX_B, owner=self.admin)
        self.post_nps([self.row()])
        self.post_nps([self.row(TAX_B, "Fora da carteira", plate="DEF2G45")])
        latest = NPSImportBatch.objects.first()
        self.client.force_login(self.operator)
        response = self.listing()
        self.assertEqual(response.context["nps_import_batch"], latest)
        self.assertEqual(self.by_tax(response), {})
        self.assertNotContains(response, "Fora da carteira")

    def test_source_filename_is_escaped_and_visible_only_to_administrators(self):
        self.supplier()
        self.post_nps([self.row()], filename="NPS & <fonte>.xlsx")
        response = self.listing()
        self.assertContains(response, "NPS &amp; &lt;fonte&gt;.xlsx")
        self.assertContains(response, "Base NPS atualizada em")
        self.client.force_login(self.operator)
        response = self.listing()
        self.assertNotContains(response, "&lt;fonte&gt;")
        self.assertContains(response, "Base NPS atualizada em")
