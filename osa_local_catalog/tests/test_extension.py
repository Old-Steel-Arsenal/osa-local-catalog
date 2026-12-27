"""The extension's own seams: switched off it answers nothing and syncs nothing, installing it
twice changes nothing, tables from when the catalog was part of the core keep their rows, and
uninstalling leaves no table and no scheduled job behind."""
from __future__ import annotations

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from ffl_core.extensions import clear_enabled_cache, registry
from ffl_integrations import data_service as ds
from ffl_integrations.distributor import local_catalog, remote_catalog
from osa_local_catalog import APP, provider, setup
from osa_local_catalog.catalog import schema, store, sync
from osa_local_catalog.catalog.backend import LocalCatalog
from osa_local_catalog.tests import catalog_testhouse
from osa_local_catalog.tests.catalog_testhouse import CODE, make_row

LOCAL = "ffl_integrations.distributor.local_catalog.is_local"


class TestExtension(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		registry.sync()

	def _switch(self, on: int):
		frappe.db.set_value("POS Extension", APP, "enabled", on)
		clear_enabled_cache()
		ds.clear_capabilities()

	def test_the_core_finds_it_and_reads_through_it(self):
		self.assertIsInstance(local_catalog.provider(), provider.LocalCatalogProvider)
		with patch(LOCAL, return_value=True):
			ds.clear_capabilities()
			self.assertIsInstance(remote_catalog._backend("rsr"), LocalCatalog)

	def test_switched_off_it_answers_nothing_and_syncs_nothing(self):
		self.addCleanup(self._switch, 1)
		self._switch(0)
		self.assertIsNone(local_catalog.provider())
		with patch(LOCAL, return_value=True), patch.object(sync, "tick", side_effect=AssertionError("ran")):
			ds.clear_capabilities()
			self.assertIsNone(provider.tick())
			self.assertEqual(ds.capability(ds.CATALOG), ds.OFF)
			self.assertIn("OSA Local Catalog", local_catalog.status()["warning"])

	def test_a_house_without_a_feed_has_no_row(self):
		self.assertEqual(provider.LocalCatalogProvider().feed_checks("davidsons"), [])

	def test_installing_over_a_catalog_from_the_core_keeps_its_rows(self):
		self.addCleanup(catalog_testhouse.purge)
		catalog_testhouse.purge()
		store.load_catalog(iter([make_row(1)]), distributor=CODE)
		setup.ensure()
		setup.ensure()
		self.assertEqual(frappe.db.sql("SELECT COUNT(*) FROM dc_offer WHERE distributor = %s", (CODE,))[0][0], 1)

	def test_uninstall_leaves_no_table_and_no_scheduled_job(self):
		from frappe.core.doctype.scheduled_job_type.scheduled_job_type import sync_jobs

		self.addCleanup(sync_jobs)
		self.addCleanup(schema.ensure)
		self.assertTrue(frappe.db.exists("Scheduled Job Type", {"method": "osa_local_catalog.provider.tick"}))
		setup.before_uninstall()
		setup.before_uninstall()
		left = frappe.db.sql("""SELECT table_name FROM information_schema.tables
			WHERE table_schema = DATABASE() AND table_name IN %s""", (tuple(schema.TABLES),))
		self.assertEqual(left, ())
		self.assertFalse(frappe.db.exists("Scheduled Job Type", {"method": ("like", f"{APP}.%")}))
