from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from corporate_access.models import CorporateIdentity
from imports_app.recovery import refresh_saved_bases
from tracking.models import Episode, Stage, Status
from tracking.services import register_update
from vehicles.models import Supplier
from . import test_monitoring_import_sync as imports
from . import test_vehicle_details as details

HEADINGS = [
    "Modelo",
    "Odômetro",
    "Teve Reboque?",
    "Idade (Dias)",
    "Desativar?",
    "Fipe",
    "Situação Anterior",
    "Situação",
    "Grupo RAC",
    "Código Situação",
    "Agência",
    "SER_GR_COMPLEX",
    "Serviço",
    "Total Gasto em Manutenção",
]
EMPTY_FIELDS = {
    "bi_odometer": None,
    "bi_age_days": None,
    "bi_deactivated": "",
    "bi_fipe": "",
    "bi_previous_situation": "",
    "bi_current_situation": "",
    "bi_agency": "",
    "bi_service_complexity": "",
    "bi_maintenance_total": None,
}


class RACHistoryDetailsTests(TestCase):
    upload = details.VehicleDetailsTests.upload
    confirm = imports.MonitoringImportSyncTests.confirm

    def setUp(self):
        imports.MonitoringImportSyncTests.setUp(self)

    def row(
        self, plate="RAC1A11", order="SS-RAC", group="RAC", supplier="1", **changes
    ):
        values = {
            "model": "VOLKSWAGEN NIVUS COMFORTLINE TSI 1.0 TURBO",
            "odometer": 78500,
            "tow": "S",
            "age": 1234,
            "deactivated": "NÃO",
            "fipe": "R$ 78.500,50",
            "previous": "24 - DISPONÍVEL",
            "current": "26 - MANUTENÇÃO",
            "agency": "FOR - ALDEOTA",
            "complexity": "MÉDIA",
            "service": "MANUTENÇÃO CORRETIVA",
            "maintenance_total": 1234.56,
        }
        values.update(changes)
        base = imports.MonitoringImportSyncTests.row(
            self, plate, order, kind="RAC", supplier=supplier
        )
        return base + [
            values["model"],
            values["odometer"],
            values["tow"],
            values["age"],
            values["deactivated"],
            values["fipe"],
            values["previous"],
            values["current"],
            group,
            26,
            values["agency"],
            values["complexity"],
            values["service"],
            values["maintenance_total"],
        ]

    def source(self, rows, **options):
        job = self.upload(rows, headings=options.pop("headings", HEADINGS), **options)
        self.confirm(job)
        return job

    def history(self, order="SS-RAC", **query):
        episode = Episode.objects.get(service_order=order)
        response = self.client.get(reverse("tracking:detail", args=[episode.pk]), query)
        self.assertEqual(response.status_code, 200)
        return response

    def facts(self, response):
        return {
            item["label"]: item["value"]
            for item in response.context["rac_vehicle_details"]
        }

    def test_rac_and_zarp_show_source_fields_and_group_below_deactivate(self):
        self.source([self.row(), self.row("ZAR1A11", "SS-ZARP", group="ZARP")])
        for order in ("SS-RAC", "SS-ZARP"):
            with self.subTest(order=order):
                response = self.history(order)
                self.assertEqual(
                    self.facts(response),
                    {
                        "Modelo": "VOLKSWAGEN NIVUS COMFORTLINE TSI 1.0 TURBO",
                        "Odômetro": "78.500 km",
                        "Teve reboque?": "Rebocado",
                        "Idade (Dias)": "1.234",
                        "Desativar?": "Não",
                        "Fipe": "R$ 78.500,50",
                        "Grupo RAC": "ZARP" if order == "SS-ZARP" else "RAC",
                        "Situação Anterior": "24 - DISPONÍVEL",
                        "Situação Atual": "26 - MANUTENÇÃO",
                        "Total Gasto em Manutenção": "R$ 1.234,56",
                    },
                )
                html = response.content.decode()
                self.assertLess(
                    html.index("Tempo parado"), html.index("data-rac-vehicle-details")
                )
                self.assertLess(
                    html.index("data-rac-vehicle-details"),
                    html.index("Última sincronização"),
                )
                self.assertContains(
                    response, "VOLKSWAGEN NIVUS COMFORTLINE TSI 1.0 TURBO"
                )
                self.assertEqual(response.context["episode"].status.name, "EM SERVICO")

    def test_supplier_and_service_facts_use_authorized_supplier_and_exact_source_columns(
        self,
    ):
        job = self.source([self.row()])
        with patch.object(
            job.stored_file.storage,
            "open",
            side_effect=AssertionError("Os detalhes não devem reabrir a planilha"),
        ):
            response = self.history()
        self.assertEqual(
            {
                item["label"]: item["value"]
                for item in response.context["supplier_service_details"]
            },
            {
                "CNPJ Fornecedor": "11.111.111/1111-11",
                "Agência": "FOR - ALDEOTA",
                "Grau de Complexidade": "MÉDIA",
                "Serviço": "MANUTENÇÃO CORRETIVA",
            },
        )
        self.assertNotContains(response, "SER_GR_COMPLEX")
        html = response.content.decode()
        self.assertLess(
            html.index("data-supplier-service-details"), html.index("Tempo parado")
        )
        self.assertLess(html.index("Desativar?"), html.index("Grupo RAC"))

    def test_agency_and_complexity_stay_separate_for_each_service_order(self):
        self.source(
            [
                self.row(
                    order="SS-1",
                    agency="AGÊNCIA 1",
                    complexity="ALTA",
                    service="FUNILARIA",
                ),
                self.row(
                    order="SS-2",
                    agency="AGÊNCIA 2",
                    complexity="BAIXA",
                    service="REVISÃO",
                ),
            ]
        )
        for order, expected in (
            ("SS-1", ("AGÊNCIA 1", "ALTA", "FUNILARIA")),
            ("SS-2", ("AGÊNCIA 2", "BAIXA", "REVISÃO")),
        ):
            episode = self.history(order).context["episode"]
            self.assertEqual(
                (
                    episode.bi_agency,
                    episode.bi_service_complexity,
                    episode.main_service,
                ),
                expected,
            )

    def test_missing_supplier_and_optional_fields_show_explicit_fallbacks(self):
        row = imports.MonitoringImportSyncTests.row(
            self, "RAC1A11", "SS-RAC", kind="RAC"
        )
        self.confirm(self.upload([row], optional=False))
        Episode.objects.update(supplier=None)
        response = self.history()
        self.assertEqual(
            {item["value"] for item in response.context["supplier_service_details"]},
            {"—"},
        )
        self.assertContains(response, "Não informado")

    def test_complexity_alias_prioritizes_exact_ser_gr_complex_and_preserves_zero(self):
        self.source(
            [self.row(agency=0, complexity=0) + ["NÃO USAR"]],
            headings=HEADINGS + ["Grau de Complexidade"],
        )
        episode = self.history().context["episode"]
        self.assertEqual(episode.bi_agency, "0")
        self.assertEqual(episode.bi_service_complexity, "0")
        headings = HEADINGS.copy()
        headings[HEADINGS.index("Agência")] = "AGENCIA"
        headings[HEADINGS.index("SER_GR_COMPLEX")] = "Grau de Complexidade"
        self.source(
            [self.row(agency="  Natal / RN ", complexity="  ALTA  ")], headings=headings
        )
        episode = self.history().context["episode"]
        self.assertEqual(
            (episode.bi_agency, episode.bi_service_complexity), ("Natal / RN", "ALTA")
        )

    def test_different_service_orders_keep_their_own_odometer_and_situations(self):
        self.source(
            [
                self.row(
                    order="SS-1",
                    odometer=200,
                    current="26",
                    fipe="001234-5",
                    maintenance_total=150.12,
                ),
                self.row(
                    order="SS-2",
                    odometer=350,
                    current="34",
                    fipe="009876-1",
                    maintenance_total=890.34,
                ),
            ]
        )
        self.assertEqual(self.facts(self.history("SS-1"))["Odômetro"], "200 km")
        self.assertEqual(self.facts(self.history("SS-2"))["Odômetro"], "350 km")
        self.assertEqual(self.facts(self.history("SS-1"))["Situação Atual"], "26")
        self.assertEqual(self.facts(self.history("SS-2"))["Situação Atual"], "34")
        self.assertEqual(self.facts(self.history("SS-1"))["Fipe"], "001234-5")
        self.assertEqual(
            self.facts(self.history("SS-1"))["Total Gasto em Manutenção"], "R$ 150,12"
        )
        self.assertEqual(
            self.facts(self.history("SS-2"))["Total Gasto em Manutenção"], "R$ 890,34"
        )

    def test_maintenance_total_reads_excel_numbers_and_brazilian_currency(self):
        cases = [
            (1234.56, "1234.56", "R$ 1.234,56"),
            ("R$\u00a01.234.567,89", "1234567.89", "R$ 1.234.567,89"),
            ("1.234", "1234.00", "R$ 1.234,00"),
            ("1234.56", "1234.56", "R$ 1.234,56"),
            (0, "0.00", "R$ 0,00"),
            ("0,00", "0.00", "R$ 0,00"),
            (-45.6, "-45.60", "R$ -45,60"),
            (2.675, "2.68", "R$ 2,68"),
            (-0.004, "0.00", "R$ 0,00"),
            ("999.999.999.999,99", "999999999999.99", "R$ 999.999.999.999,99"),
        ]
        self.source(
            [
                self.row(f"MNT{index:04d}", f"SS-{index}", maintenance_total=value)
                for index, (value, _, _) in enumerate(cases)
            ]
        )
        for index, (_, stored, displayed) in enumerate(cases):
            with self.subTest(index=index):
                response = self.history(f"SS-{index}")
                self.assertEqual(
                    response.context["episode"].bi_maintenance_total, Decimal(stored)
                )
                self.assertEqual(
                    self.facts(response)["Total Gasto em Manutenção"], displayed
                )

    def test_invalid_maintenance_totals_remain_unknown_without_losing_the_episode(self):
        values = [
            None,
            "",
            "—",
            True,
            False,
            "NaN",
            "Infinity",
            "1,234.56",
            "<script>alert(1)</script>",
            "1.000.000.000.000,00",
        ]
        self.source(
            [
                self.row(f"INV{index:04d}", f"SS-{index}", maintenance_total=value)
                for index, value in enumerate(values)
            ]
        )
        self.assertEqual(Episode.objects.count(), len(values))
        for index, value in enumerate(values):
            with self.subTest(value=value):
                response = self.history(f"SS-{index}")
                self.assertIsNone(response.context["episode"].bi_maintenance_total)
                self.assertEqual(self.facts(response)["Total Gasto em Manutenção"], "—")
                self.assertNotContains(response, "<script>alert(1)</script>")

    def test_situation_column_takes_priority_over_legacy_alias_and_vehicle_code(self):
        for current, expected in (
            ("35 - PREPARAÇÃO", "35 - PREPARAÇÃO"),
            (0, "0"),
            (None, "—"),
        ):
            with self.subTest(current=current):
                self.source(
                    [self.row(current=current) + ["24 - COLUNA LEGADA"]],
                    headings=HEADINGS + ["Situação Atual"],
                )
                response = self.history()
                self.assertEqual(self.facts(response)["Situação Atual"], expected)
                self.assertEqual(response.context["episode"].bi_vehicle_status, "26")
                self.assertEqual(response.context["episode"].status.name, "EM SERVICO")

    def test_deactivate_question_column_takes_priority_and_preserves_false_and_blank(
        self,
    ):
        for value, expected, legacy in (
            ("S", "Sim", "N"),
            ("N", "Não", "S"),
            (True, "Sim", False),
            (False, "Não", True),
            (None, "—", "S"),
        ):
            with self.subTest(value=value):
                self.source(
                    [self.row(deactivated=value) + [legacy]],
                    headings=HEADINGS + ["Desativado"],
                )
                response = self.history()
                self.assertEqual(self.facts(response)["Desativar?"], expected)
                self.assertIsNone(response.context["episode"].closed_at)
                self.assertFalse(response.context["episode"].vehicle.is_deleted)

    def test_false_flags_and_zero_values_are_not_replaced_by_missing_data(self):
        self.source([self.row(odometer=0, age=0, tow="N", deactivated=False, fipe=0)])
        facts = self.facts(self.history())
        self.assertEqual(facts["Odômetro"], "0 km")
        self.assertEqual(facts["Idade (Dias)"], "0")
        self.assertEqual(facts["Desativar?"], "Não")
        self.assertEqual(facts["Teve reboque?"], "Não")
        self.assertEqual(facts["Fipe"], "0")
        self.assertNotContains(self.history(), "Rebocado")

    def test_missing_columns_are_explicit_without_inventing_values(self):
        row = imports.MonitoringImportSyncTests.row(
            self, "RAC1A11", "SS-RAC", kind="RAC"
        )
        self.confirm(self.upload([row], optional=False))
        self.assertEqual(set(self.facts(self.history()).values()), {"—"})
        self.assertNotContains(self.history(), "Rebocado")

    def test_preview_keeps_data_and_confirmation_updates_or_clears_source_values(self):
        self.source([self.row()])
        preview = self.upload(
            [
                self.row(
                    odometer=90000,
                    age=2000,
                    tow="N",
                    current="34",
                    agency="RECIFE",
                    complexity="ALTA",
                    maintenance_total="R$ 7.200,50",
                )
            ],
            headings=HEADINGS,
        )
        self.assertEqual(self.facts(self.history())["Odômetro"], "78.500 km")
        self.assertEqual(self.history().context["episode"].bi_agency, "FOR - ALDEOTA")
        self.assertEqual(
            self.facts(self.history())["Total Gasto em Manutenção"], "R$ 1.234,56"
        )
        self.confirm(preview)
        self.assertEqual(self.facts(self.history())["Odômetro"], "90.000 km")
        self.assertEqual(self.facts(self.history())["Situação Atual"], "34")
        self.assertEqual(self.history().context["episode"].bi_agency, "RECIFE")
        self.assertEqual(
            self.facts(self.history())["Total Gasto em Manutenção"], "R$ 7.200,50"
        )
        self.assertEqual(
            self.history().context["episode"].bi_service_complexity, "ALTA"
        )
        row = imports.MonitoringImportSyncTests.row(
            self, "RAC1A11", "SS-RAC", kind="RAC"
        )
        self.confirm(self.upload([row], optional=False))
        fields = self.facts(self.history())
        self.assertEqual(fields["Odômetro"], "—")
        self.assertEqual(fields["Fipe"], "—")
        self.assertNotEqual(fields["Modelo"], "—")
        self.assertEqual(self.history().context["episode"].bi_agency, "")
        self.assertEqual(self.history().context["episode"].bi_service_complexity, "")
        self.assertIsNone(self.history().context["episode"].bi_maintenance_total)
        self.assertEqual(self.facts(self.history())["Total Gasto em Manutenção"], "—")

    def test_saved_file_recovery_preserves_manual_data_and_history_and_is_idempotent(
        self,
    ):
        self.source([self.row()])
        episode = Episode.objects.get()
        stage = Stage.objects.create(name="Etapa manual RAC")
        status = Status.objects.create(name="Status manual RAC", stage=stage)
        update = register_update(
            episode=episode,
            user=self.admin,
            comment="Contato RAC preservado",
            status=status,
        )
        Episode.objects.update(**EMPTY_FIELDS, odometer=999)
        before = Episode.objects.values().get()
        self.assertEqual(refresh_saved_bases()["vehicle_details"], 1)
        after = Episode.objects.values().get()
        self.assertEqual(after["bi_odometer"], 78500)
        self.assertEqual(after["bi_fipe"], "R$ 78.500,50")
        self.assertEqual(after["bi_current_situation"], "26 - MANUTENÇÃO")
        self.assertEqual(after["bi_deactivated"], "Não")
        self.assertEqual(after["bi_agency"], "FOR - ALDEOTA")
        self.assertEqual(after["bi_service_complexity"], "MÉDIA")
        self.assertEqual(after["bi_maintenance_total"], Decimal("1234.56"))
        for field in EMPTY_FIELDS:
            before.pop(field)
            after.pop(field)
        self.assertEqual(after, before)
        self.assertTrue(episode.updates.filter(pk=update.pk).exists())
        response = self.history()
        self.assertContains(response, "Contato RAC preservado")
        self.assertEqual(self.facts(response)["Situação Atual"], "26 - MANUTENÇÃO")
        self.assertEqual(response.context["episode"].status, status)
        self.assertEqual(refresh_saved_bases()["vehicle_details"], 0)

    def test_recovery_requires_current_presence_and_exact_confirmation_supplier_and_ss(
        self,
    ):
        job = self.source([self.row(f"RAC{i}A00", f"SS-{i}") for i in range(6)])
        episodes = list(Episode.objects.order_by("pk"))
        Episode.objects.update(**EMPTY_FIELDS)
        Episode.objects.filter(pk=episodes[1].pk).update(bi_present=False)
        Episode.objects.filter(pk=episodes[2].pk).update(
            bi_last_sync=job.confirmed_at + timedelta(seconds=1)
        )
        other = Supplier.objects.create(
            tax_id="2" * 14, legal_name="Outra oficina", display_name="Outra oficina"
        )
        Episode.objects.filter(pk=episodes[3].pk).update(supplier=other)
        Episode.objects.filter(pk=episodes[4].pk).update(service_order="OUTRA-SS")
        Episode.objects.filter(pk=episodes[5].pk).update(closed_at=timezone.now())
        self.assertEqual(refresh_saved_bases()["vehicle_details"], 1)
        for index, episode in enumerate(episodes):
            episode.refresh_from_db()
            self.assertEqual(episode.bi_odometer, 78500 if index == 0 else None)
            self.assertEqual(
                episode.bi_maintenance_total, Decimal("1234.56") if index == 0 else None
            )
            self.assertEqual(episode.bi_agency, "FOR - ALDEOTA" if index == 0 else "")
            self.assertEqual(
                episode.bi_service_complexity, "MÉDIA" if index == 0 else ""
            )

    def test_private_provider_vehicle_details_remain_outside_the_authorized_portfolio(
        self,
    ):
        self.source(
            [
                self.row(),
                self.row(
                    "PRV1A11",
                    "SS-PRIVADA",
                    supplier="2",
                    fipe="FIPE PRIVADA",
                    maintenance_total=999999.99,
                ),
            ]
        )
        owner = get_user_model().objects.create_user(
            "rac_owner", email="rac.owner.fixture@localiza.com"
        )
        CorporateIdentity.objects.create(
            user=owner, email=owner.email, verified_at=timezone.now()
        )
        owner.user_permissions.add(Permission.objects.get(codename="view_episode"))
        Supplier.objects.filter(tax_id="1" * 14).update(owner=owner)
        self.client.force_login(owner)
        self.assertContains(self.history(), "78.500 km")
        private = Episode.objects.get(service_order="SS-PRIVADA")
        response = self.client.get(reverse("tracking:detail", args=[private.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertNotContains(response, "FIPE PRIVADA", status_code=404)
        self.assertNotContains(response, "R$ 999.999,99", status_code=404)

    def test_imported_text_is_escaped_in_all_displayed_source_fields(self):
        payload = '<img src=x onerror="alert(1)">'
        self.source(
            [
                self.row(
                    model=payload,
                    fipe=payload,
                    previous=payload,
                    current=payload,
                    agency=payload,
                    complexity=payload,
                    service=payload,
                    group=payload,
                )
            ]
        )
        response = self.history()
        self.assertNotContains(response, payload)
        self.assertContains(response, "&lt;img src=x onerror=&quot;", count=8)

    def test_extra_rac_fields_are_not_displayed_for_gf_or_subscription(self):
        rows = [self.row("GFA1A11", "SS-GF"), self.row("ASG1A11", "SS-AS")]
        rows[0][7], rows[1][7] = "GF", "ASSINATURA"
        self.source(rows, segment="GF")
        for order in ("SS-GF", "SS-AS"):
            response = self.history(order)
            self.assertEqual(response.context["rac_vehicle_details"], [])
            self.assertNotContains(response, "data-rac-vehicle-details")
            self.assertContains(response, "data-supplier-service-details")
            self.assertEqual(response.context["episode"].bi_agency, "FOR - ALDEOTA")
            self.assertEqual(response.context["episode"].bi_service_complexity, "MÉDIA")

    def test_header_aliases_and_invalid_numbers_do_not_drop_the_vehicle(self):
        headings = [
            "MODELO_DO_VEÍCULO",
            "ODOMETRO",
            "TEVE_REBOQUE?",
            "IDADE_(DIAS)",
            "DESATIVADO",
            "FIPE",
            "SITUAÇÃO_ANTERIOR",
            "SITUAÇÃO_ATUAL",
            "Grupo RAC",
            "Código Situação",
            "AGENCIA",
            "SER_GR_COMPLEX",
            "Serviço",
            "TOTAL_GASTO_EM_MANUTENCAO",
        ]
        self.source(
            [self.row(odometer="12.345,0", age="0,0", deactivated="S")],
            headings=headings,
        )
        fields = self.facts(self.history())
        self.assertEqual(fields["Odômetro"], "12.345 km")
        self.assertEqual(fields["Idade (Dias)"], "0")
        self.assertEqual(fields["Desativar?"], "Sim")
        self.assertEqual(fields["Situação Atual"], "26 - MANUTENÇÃO")
        self.source([self.row(odometer="-1", age="não informada")])
        fields = self.facts(self.history())
        self.assertEqual(fields["Odômetro"], "—")
        self.assertEqual(fields["Idade (Dias)"], "—")
