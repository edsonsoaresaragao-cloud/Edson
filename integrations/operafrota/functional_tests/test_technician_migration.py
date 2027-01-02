from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone


class TechnicianMigrationTests(TransactionTestCase):
    def test_upgrade_populates_directory_and_preserves_original_source_and_review(self):
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        previous = [("suppliers", "0005_technician_reference")]
        try:
            executor.migrate(previous)
            old = executor.loader.project_state(previous).apps
            User = old.get_model("auth", "User")
            Region = old.get_model("vehicles", "Region")
            Supplier = old.get_model("vehicles", "Supplier")
            Catalog = old.get_model("suppliers", "SupplierNPSCatalog")
            Reference = old.get_model("suppliers", "SupplierTechnicianReference")
            user = User.objects.create(
                username="migration.fixture", email="migration.fixture@localiza.com"
            )
            region = Region.objects.create(code="NDE3", name="NDE3 de teste")
            supplier = Supplier.objects.create(
                tax_id="01234567000189",
                display_name="Oficina preservada",
                legal_name="Oficina preservada",
                region=region,
                owner=user,
                owner_manual=True,
                owner_source_name="  TÉCNICA da fonte  ",
            )
            Catalog.objects.create(
                supplier_id=supplier.pk,
                display_name="Nome do arquivo",
                owner_name="Outra técnica",
                district="NDE3",
                source_name="migração-sintética.xlsx",
                imported_at=timezone.now(),
            )
            Reference.objects.create(
                tax_id=supplier.tax_id,
                technician_name="Técnica confirmada antes",
                reason="Conferida antes da atualização.",
                source_fingerprint="legacy",
                reviewed_by_id=user.pk,
            )
            before = {
                "suppliers": list(Supplier.objects.values()),
                "catalog": list(Catalog.objects.values()),
                "reviews": list(Reference.objects.values()),
            }
            executor = MigrationExecutor(connection)
            executor.migrate(latest)
            current = executor.loader.project_state(latest).apps
            NewSupplier = current.get_model("vehicles", "Supplier")
            NewCatalog = current.get_model("suppliers", "SupplierNPSCatalog")
            NewReference = current.get_model("suppliers", "SupplierTechnicianReference")
            self.assertEqual(list(NewSupplier.objects.values()), before["suppliers"])
            self.assertEqual(list(NewCatalog.objects.values()), before["catalog"])
            review = NewReference.objects.get()
            self.assertEqual(review.technician.name, "Técnica confirmada antes")
            self.assertEqual(review.technician.origin_region_id, region.pk)
            after = list(NewReference.objects.values())[0]
            after.pop("technician_id")
            self.assertFalse(after.pop("automatically_linked"))
            self.assertEqual(after, before["reviews"][0])
            self.assertTrue(
                current.get_model("suppliers", "TechnicianAlias").objects.exists()
            )
        finally:
            MigrationExecutor(connection).migrate(latest)
