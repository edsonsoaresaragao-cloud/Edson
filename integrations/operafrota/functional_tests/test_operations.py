"""Exercise the received Administration and Excel imports with synthetic data only."""

from datetime import date
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook

from corporate_access.models import CorporateIdentity
from operations.views import _score, _tax
from suppliers.models import NPSResponse, NPSSnapshot
from vehicles.models import Supplier


class OperationsTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser(
            "operations_admin",
            "operations.admin.fixture@localiza.com",
            "Test-Operations-Password-12!",
        )
        self.operator = User.objects.create_user(
            "operations_operator",
            email="operations.operator.fixture@localiza.com",
            first_name="Técnico",
            last_name="Sintético",
        )
        self.operator.user_permissions.add(
            Permission.objects.get(codename="view_episode")
        )
        for user in [self.admin, self.operator]:
            CorporateIdentity.objects.create(
                user=user, email=user.email, verified_at=timezone.now()
            )
        self.client.force_login(self.admin)

    def excel(self, headers, rows):
        wb = Workbook()
        ws = wb.active
        ws.append(["Planilha sintética de teste"])
        ws.append(headers)
        for row in rows:
            ws.append(row)
        stream = BytesIO()
        wb.save(stream)
        wb.close()
        return SimpleUploadedFile(
            "fixture.xlsx",
            stream.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    def network(self, rows):
        return self.excel(
            ["DIVISIONAL", "CNPJ", "NOME_FANT", "TÉCNICO", "DISTRITAL", "CIDADE", "UF"],
            rows,
        )

    def nps(self, rows):
        return self.excel(
            [
                "Data de Resposta",
                "Nota",
                "Fornecedor",
                "CNPJ Fornecedor",
                "Comentários",
                "SS",
                "Placa",
            ],
            rows,
        )

    def test_non_admins_and_unconfirmed_users_cannot_view_or_run_imports(self):
        paths = [
            reverse("operations:admin_center"),
            reverse("operations:network_import"),
            reverse("operations:nps_import"),
        ]
        for path in paths:
            self.assertEqual(self.client.get(path).status_code, 200)
        self.client.force_login(self.operator)
        for path in paths:
            self.assertEqual(self.client.get(path).status_code, 302)
        self.assertEqual(
            self.client.post(
                paths[1],
                {
                    "file": self.network(
                        [
                            [
                                "NDE",
                                "12345678000199",
                                "Fornecedor fixture",
                                "Técnico Sintético",
                                "TESTE",
                                "",
                                "CE",
                            ]
                        ]
                    )
                },
            ).status_code,
            302,
        )
        self.assertFalse(Supplier.objects.exists())
        self.client.force_login(self.admin)
        CorporateIdentity.objects.filter(user=self.admin).update(verified_at=None)
        self.assertEqual(
            self.client.post(paths[1], {"file": self.network([])}).status_code, 302
        )
        self.assertFalse(Supplier.objects.exists())

    def test_import_post_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(
            client.post(
                reverse("operations:network_import"), {"file": self.network([])}
            ).status_code,
            403,
        )
        self.assertFalse(Supplier.objects.exists())

    def test_network_reads_accented_headers_filters_division_and_preserves_manual_owner(
        self,
    ):
        existing = Supplier.objects.create(
            tax_id="12345678000199",
            legal_name="Nome antigo",
            display_name="Nome antigo",
            owner=self.admin,
            owner_manual=True,
        )
        rows = [
            [
                "NDE",
                "12.345.678/0001-99",
                "Fornecedor atualizado",
                "Técnico Sintético / Outro técnico",
                "FIXTURE",
                "Fortaleza",
                "CE",
            ],
            [
                "NDE",
                1234567000189,
                "Fornecedor com zero inicial",
                "Técnico Sintético",
                "FIXTURE",
                "",
                "CE",
            ],
            [
                "SUL",
                "22222222000122",
                "Outra divisional",
                "Técnico Sintético",
                "OUTRA",
                "",
                "SC",
            ],
            ["NDE", "00000000000000", "Inválido", "", "FIXTURE", "", "CE"],
            ["NDE", "123456789012345", "CNPJ longo inválido", "", "FIXTURE", "", "CE"],
        ]
        for _ in range(2):
            self.assertEqual(
                self.client.post(
                    reverse("operations:network_import"), {"file": self.network(rows)}
                ).status_code,
                302,
            )
        existing.refresh_from_db()
        self.assertEqual(existing.owner, self.admin)
        self.assertEqual(existing.display_name, "Fornecedor atualizado")
        self.assertEqual(existing.owner_source_name, "Técnico Sintético")
        self.assertEqual(Supplier.objects.count(), 2)
        self.assertEqual(
            Supplier.objects.get(tax_id="01234567000189").owner, self.operator
        )

    def test_name_alone_cannot_claim_a_portfolio_and_ambiguous_names_remain_unassigned(
        self,
    ):
        User = get_user_model()
        impostor = User.objects.create_user(
            "unprivileged",
            email="unprivileged.fixture@localiza.com",
            first_name="Nome",
            last_name="Imitado",
        )
        ambiguous = User.objects.create_user(
            "ambiguous",
            email="ambiguous.fixture@localiza.com",
            first_name="Técnico",
            last_name="Sintético",
        )
        ambiguous.user_permissions.add(Permission.objects.get(codename="view_episode"))
        self.assertEqual(
            self.client.post(
                reverse("operations:network_import"),
                {
                    "file": self.network(
                        [
                            [
                                "NDE",
                                "11111111000111",
                                "Nome não autorizado",
                                impostor.get_full_name(),
                                "FIXTURE",
                                "",
                                "CE",
                            ],
                            [
                                "NDE",
                                "22222222000122",
                                "Nome ambíguo",
                                "Técnico Sintético",
                                "FIXTURE",
                                "",
                                "CE",
                            ],
                        ]
                    )
                },
            ).status_code,
            302,
        )
        self.assertFalse(Supplier.objects.exclude(owner=None).exists())

    def test_nps_is_idempotent_and_recalculates_each_supplier_month(self):
        june, july = date(2026, 6, 5), date(2026, 7, 5)
        rows = [
            [
                june,
                9,
                "Fornecedor NPS fixture",
                "12345678000199",
                "Ótimo serviço",
                "SS1",
                "ABC1D23",
            ],
            [
                june,
                8,
                "Fornecedor NPS fixture",
                "12345678000199",
                "Regular",
                "SS2",
                "DEF2G45",
            ],
            [
                july,
                0,
                "Fornecedor NPS fixture",
                "12345678000199",
                "Ruim",
                "SS3",
                "GHI3J67",
            ],
        ]
        endpoint = reverse("operations:nps_import")
        self.assertEqual(
            self.client.post(endpoint, {"file": self.nps(rows)}).status_code, 302
        )
        rows.append(
            [
                june,
                3,
                "Fornecedor NPS fixture",
                "12345678000199",
                "Fraco",
                "SS4",
                "JKL4M89",
            ]
        )
        self.assertEqual(
            self.client.post(endpoint, {"file": self.nps(rows)}).status_code, 302
        )
        self.assertEqual(
            self.client.post(endpoint, {"file": self.nps(rows)}).status_code, 302
        )
        self.assertEqual(NPSResponse.objects.count(), 4)
        self.assertTrue(NPSResponse.objects.filter(comment="Ótimo serviço").exists())
        self.assertEqual(Supplier.objects.count(), 1)
        june_snapshot = NPSSnapshot.objects.get(reference_period=date(2026, 6, 1))
        self.assertEqual(
            (
                june_snapshot.responses,
                june_snapshot.promoters,
                june_snapshot.neutrals,
                june_snapshot.detractors,
            ),
            (3, 1, 1, 1),
        )
        self.assertEqual(june_snapshot.nps, Decimal("0.00"))
        self.assertEqual(
            NPSSnapshot.objects.get(reference_period=date(2026, 7, 1)).nps,
            Decimal("-100.00"),
        )

    def test_invalid_nps_rows_are_skipped_without_losing_valid_rows(self):
        valid = [
            date(2026, 6, 5),
            10,
            "Fornecedor fixture",
            "12345678000199",
            "Válido",
            "SS1",
            "ABC1D23",
        ]
        rows = [valid]
        for field, value in [
            (0, "não é data"),
            (1, 8.5),
            (1, "NaN"),
            (1, "Infinity"),
            (3, "00000000000000"),
            (3, "123456789012345"),
        ]:
            invalid = valid.copy()
            invalid[field] = value
            rows.append(invalid)
        self.assertEqual(
            self.client.post(
                reverse("operations:nps_import"), {"file": self.nps(rows)}
            ).status_code,
            302,
        )
        self.assertEqual(NPSResponse.objects.count(), 1)
        self.assertEqual(NPSSnapshot.objects.get().nps, Decimal("100.00"))

    def test_import_rolls_back_on_database_error_and_invalid_workbook_is_readable(self):
        endpoint = reverse("operations:network_import")
        original = Supplier.save
        calls = 0

        def fail_second(supplier, *args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 3:
                raise IntegrityError("synthetic database failure")
            return original(supplier, *args, **kwargs)

        with patch.object(Supplier, "save", fail_second):
            response = self.client.post(
                endpoint,
                {
                    "file": self.network(
                        [
                            [
                                "NDE",
                                "11111111000111",
                                "Primeiro",
                                "",
                                "FIXTURE",
                                "",
                                "CE",
                            ],
                            [
                                "NDE",
                                "22222222000122",
                                "Segundo",
                                "",
                                "FIXTURE",
                                "",
                                "CE",
                            ],
                        ]
                    )
                },
            )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Falha na importacao da rede")
        self.assertFalse(Supplier.objects.exists())
        response = self.client.post(
            endpoint, {"file": SimpleUploadedFile("corrupt.xlsx", b"not a workbook")}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Importar rede de fornecedores NDE")
        self.assertFalse(Supplier.objects.exists())

    def test_numeric_validation_never_truncates_identifiers_or_fractional_scores(self):
        self.assertEqual(_tax(1234567000189.0), "01234567000189")
        self.assertEqual(_tax("12.345.678/0001-99"), "12345678000199")
        for value in ["123456789012345", "00.000.000/0000-00", -1, 12.5, float("inf")]:
            self.assertEqual(_tax(value), "")
        self.assertEqual(_score("9.0"), 9)
        for value in ["9.5", "NaN", "Infinity", -1, 11, None]:
            self.assertIsNone(_score(value))
