"""The core's category follower (``ffl_integrations/catalog_master.py``) over a real local
catalog: an FFL-flag change in a feed is reported exactly as the Data Service's is."""
from __future__ import annotations

from unittest import mock

import frappe

from ffl_integrations import catalog_master as cm
from ffl_integrations import data_service as ds
from ffl_integrations.data_service import client
from ffl_integrations.distributor import catalog
from ffl_integrations.tests import catalog_stub
from ffl_integrations.tests.test_data_service_off import _Case, upc
from osa_local_catalog.catalog import store
from osa_local_catalog.tests import catalog_testhouse
from osa_local_catalog.tests.catalog_testhouse import CODE, make_row

LOCAL = "ffl_integrations.distributor.local_catalog.is_local"


class _LocalFollowFixtures(_Case):
	"""A local test house, its Items and the follower's baseline (no tests here)."""

	def setUp(self):
		super().setUp()
		catalog_testhouse.purge()
		catalog_testhouse.install(CODE)
		self.addCleanup(catalog_testhouse.uninstall)
		self.addCleanup(catalog_testhouse.purge)      # commits: runs after the rollback below
		self.addCleanup(frappe.db.rollback)
		frappe.cache().delete_value(cm.FeedLegalMarks.KEY)
		self.addCleanup(frappe.cache().delete_value, cm.FeedLegalMarks.KEY)
		self.group = "Misc Accessory" if frappe.db.exists("Item Group", "Misc Accessory") else "All Item Groups"

	def _item(self, code, upc):
		if frappe.db.exists("Item", code):
			frappe.delete_doc("Item", code, ignore_permissions=True, force=True)
		frappe.get_doc({"doctype": "Item", "item_code": code, "item_name": code, "upc": upc,
			"item_group": self.group, "stock_uom": "Nos", "is_stock_item": 1,
			"has_serial_no": 0, "is_firearm": 0}).insert(ignore_permissions=True)

	def _baseline(self, cursor):
		"""After the store's last commit: these writes roll back with the test."""
		frappe.db.delete("Error Log", {"method": ("like", "Catalog category: D1-%")})
		frappe.db.set_single_value(cm.SETTINGS, {"category_mirror": cm.MODE_APPLY,
			"category_products_cursor": cursor, "category_products_baselined": 1})

	def _review_log(self, item):
		rows = frappe.get_all("Error Log", filters={"method": f"Catalog category: {item} needs review"},
			fields=["error"], order_by="creation desc")
		self.assertEqual(len(rows), 1, f"one review entry for {item}")
		return rows[0].error


class TestLocalFollowsAnFflFlagChangeLikeTheDataService(_LocalFollowFixtures):
	"""A feed change of an FFL flag reaches the Item the same way in both
	modes — the owner is told, nothing about the firearm is changed by itself."""

	def test_both_modes_report_the_same_firearm_difference(self):
		upc_local = upc("99990000007")
		# The local catalog: the house unflags, then flags the product (both loads commit,
		# so they come first; nothing after them commits).
		store.load_catalog(iter([make_row(7, upc=upc_local, ffl_required=False)]), distributor=CODE)
		with mock.patch(LOCAL, return_value=True):
			ds.clear_capabilities()
			head = cm.feed_head()
			store.load_catalog(iter([make_row(7, upc=upc_local, ffl_required=True)]), distributor=CODE)
			self._baseline(head)
			self._item("D1-LOCAL-FLAG", upc_local)
			with mock.patch.object(catalog, "houses", return_value=[{"name": "Test House", "provider": CODE}]), \
					mock.patch.object(client, "_request", side_effect=AssertionError("reached the client")):
				local = cm.follow_product_changes()
		local_log = self._review_log("D1-LOCAL-FLAG")

		# The Data Service (stub): the master's legal answer flips the same way.
		self.mode("data_service")
		cm.upsert_nodes([{"slug": "accessories-other", "name": "Other Accessories", "level": 1}])  # mirrored
		upc_ds = upc("70000000091")
		stub = catalog_stub.seed_catalog([{"rsr_stock_number": "D1-DS-FLAG", "upc": upc_ds,
			"short_description": "D1 FLAG WIDGET", "ffl_required": 0, "department_number": "13"}])
		stub.set_master(upc_ds, "accessories-other", is_firearm=False)
		self._baseline(stub.products_changes("")["cursor"])
		self._item("D1-DS-FLAG", upc_ds)
		frappe.db.set_value("Item", "D1-DS-FLAG", "catalog_category", "accessories-other")
		stub.set_master(upc_ds, "accessories-other", is_firearm=True)
		service = cm.follow_product_changes()
		service_log = self._review_log("D1-DS-FLAG")

		self.assertEqual((local["issues"], service["issues"]), (1, 1))
		self.assertEqual(local_log, service_log)
		self.assertIn("firearm=True", local_log)
		for code in ("D1-LOCAL-FLAG", "D1-DS-FLAG"):   # never applied
			self.assertEqual(frappe.db.get_value("Item", code, ["is_firearm", "item_group"]), (0, self.group))

	def test_an_unchanged_flag_reports_nothing(self):
		code = upc("99990000008")
		store.load_catalog(iter([make_row(8, upc=code, ffl_required=False)]), distributor=CODE)
		with mock.patch(LOCAL, return_value=True):
			ds.clear_capabilities()
			self._baseline("")
			before = self.error_logs()
			self._item("D1-LOCAL-SAME", code)
			with mock.patch.object(catalog, "houses", return_value=[{"name": "Test House", "provider": CODE}]):
				out = cm.follow_product_changes()
		self.assertEqual(out["issues"], 0)
		self.assertEqual(self.error_logs(), before)


class TestLocalFollowerCostAndDedupe(_LocalFollowFixtures):
	"""Items 4 and 7: the local follower reads offers in one batch a page for the
	Items it checks, keeps its digests in one cache value (one read a tick, one write
	a page, no delete when nothing is stored), and records a report only after its
	Error Log row and the page commit went through."""

	def _local_page(self, rows, items):
		"""Load ``rows`` after a baseline and create ``items`` [(code, upc, extra)]."""
		store.load_catalog(iter([make_row(n, **dict(r, ffl_required=False)) for n, r in rows]),
			distributor=CODE)
		head = cm.feed_head()
		store.load_catalog(iter([make_row(n, **r) for n, r in rows]), distributor=CODE)
		self._baseline(head)
		for code, code_upc, extra in items:
			self._item(code, code_upc)
			if extra:
				frappe.db.set_value("Item", code, extra)
		return head

	def _run(self):
		with mock.patch.object(catalog, "houses", return_value=[{"name": "Test House", "provider": CODE}]), \
				mock.patch.object(client, "_request", side_effect=AssertionError("reached the client")):
			return cm.follow_product_changes()

	def test_one_batch_and_one_cache_value_a_page(self):
		u = [upc(f"9999000002{i}") for i in range(4)]
		with mock.patch(LOCAL, return_value=True):
			ds.clear_capabilities()
			head = self._local_page([(20 + i, {"upc": u[i], "ffl_required": True}) for i in range(4)], [
				("D1-COST-A", u[0], None), ("D1-COST-B", u[1], None),
				("D1-COST-SER", u[2], {"has_serial_no": 1}),
				("D1-COST-FILED", u[3], None)])
			frappe.db.sql("UPDATE `tabItem` SET catalog_category='accessories-other' WHERE name='D1-COST-FILED'")
			cache = frappe.cache()
			batch = mock.Mock(wraps=catalog.batch)
			with mock.patch.object(catalog, "batch", batch), \
					mock.patch.object(cache, "get_value", wraps=cache.get_value) as get, \
					mock.patch.object(cache, "set_value", wraps=cache.set_value) as put, \
					mock.patch.object(cache, "delete_value", wraps=cache.delete_value) as delete:
				out = self._run()
			self.assertEqual(out["issues"], 2)                          # A and B only
			self.assertEqual(batch.call_count, 1)                       # one page, one read
			self.assertEqual(sorted(batch.call_args[0][0]), sorted([u[0], u[1]]))
			mark_key = cm.FeedLegalMarks.KEY
			self.assertEqual([c for c in get.call_args_list if c.args[:1] == (mark_key,)], [mock.call(mark_key)])
			self.assertEqual(len([c for c in put.call_args_list if c.args[:1] == (mark_key,)]), 1)
			self.assertFalse([c for c in delete.call_args_list if mark_key in str(c)])
			self.assertEqual(sorted(cm.FeedLegalMarks().stored), ["D1-COST-A", "D1-COST-B"])

			# The same products again (a price change): nothing reported, nothing written.
			self._baseline(head)
			with mock.patch.object(cache, "set_value", wraps=cache.set_value) as put, \
					mock.patch.object(cache, "delete_value", wraps=cache.delete_value) as delete:
				self.assertEqual(self._run()["issues"], 0)
			self.assertFalse([c for c in put.call_args_list if c.args[:1] == (mark_key,)])
			self.assertFalse([c for c in delete.call_args_list if mark_key in str(c)])

	def test_a_report_is_recorded_only_after_it_is_logged_and_committed(self):
		code_upc = upc("99990000031")
		with mock.patch(LOCAL, return_value=True):
			ds.clear_capabilities()
			head = self._local_page([(31, {"upc": code_upc, "ffl_required": True})],
				[("D1-ORDER", code_upc, None)])
			with mock.patch.object(cm.frappe, "log_error", side_effect=RuntimeError("log down")), \
					self.assertRaises(RuntimeError):
				self._run()
			self.assertNotIn("D1-ORDER", cm.FeedLegalMarks().stored)
			self._baseline(head)
			with mock.patch.object(cm, "commit", side_effect=RuntimeError("commit failed")), \
					self.assertRaises(RuntimeError):
				self._run()
			self.assertNotIn("D1-ORDER", cm.FeedLegalMarks().stored)
			self._baseline(head)
			self.assertEqual(self._run()["issues"], 1)                 # still reported
			self.assertIn("D1-ORDER", cm.FeedLegalMarks().stored)
