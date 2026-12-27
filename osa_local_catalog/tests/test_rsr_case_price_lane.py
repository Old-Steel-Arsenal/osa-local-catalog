"""RSR's full-case price in the local catalog: the ``case_price`` lane (parse, page, write,
skip when unconfigured, defer in the maintenance window, refuse a partial read). Only RSR's
HTTP is faked. What the POS does with the price is tested in the core (test_rsr_case_price)."""
from __future__ import annotations

import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

import frappe

from ffl_integrations.rsr.api_client import RSRClient, RSRConfig
from osa_local_catalog.catalog import store, sync
from osa_local_catalog.catalog.backend import LocalCatalog
from osa_local_catalog.catalog.drivers import rsr
from osa_local_catalog.tests.rsr_synth import catalog_text, sku
from osa_local_catalog.tests.test_catalog_local_rsr import TCODE, _age_runs, _runs
from osa_local_catalog.tests.test_catalog_local_rsr import _Base as _RsrLaneBase

def _item(n, case="", per_case="0", dealer="9.99"):
	return {"SKU": sku(n), "UnitOfMeasure": "BX", "ItemsPerUnit": "20", "ItemsPerCase": "1000",
		"UnitsPerCase": per_case, "DealerPrice": dealer, "DealerCasePrice": case}


class _Session:
	"""Answers get-items like RSR: TotalFound for the whole book, at most ``cap``
	items a page. Everything else is a test failure."""

	def __init__(self, items, cap=None, fail_at=None, total=None):
		self.items, self.cap, self.fail_at, self.total = list(items), cap, fail_at, total
		self.bodies = []

	def request(self, method, url, json=None, timeout=None):
		assert url.endswith("/get-items"), url
		self.bodies.append(dict(json))
		off, limit = int(json["Offset"]), int(json["Limit"])
		resp = mock.MagicMock(status_code=200, content=b"x")
		if self.fail_at is not None and off >= self.fail_at:
			resp.json.return_value = {"StatusCode": "99", "StatusMssg": "Failed to login"}
			return resp
		page = self.items[off:off + min(limit, self.cap or limit)]
		resp.json.return_value = {"StatusCode": "00", "RowCount": str(len(page)),
			"TotalFound": str(len(self.items) if self.total is None else self.total), "Items": page}
		return resp


def _client(session, hour_et=12):
	config = RSRConfig(api_base_url="https://rsr.invalid", pos_indicator="I",
		dealer_account="D1", dealer_password="pw", fulfillment_account="",
		fulfillment_password="", api_enabled=True)
	client = RSRClient(config, session=session)
	client._now_et = lambda: datetime(2026, 10, 28, hour_et, 30, tzinfo=ZoneInfo("America/New_York"))
	return client


class TestCasePriceParse(unittest.TestCase):
	def test_an_item_reads_per_unit_price_and_case_size(self):
		self.assertEqual(rsr.case_price_row(_item(1, "7.83", "50", "7.99")), (sku(1), 7.83, 50))
		self.assertEqual(rsr.case_price_row(_item(2, "$1,234.50", "4")), (sku(2), 1234.5, 4))
		self.assertEqual(rsr.case_price_row(_item(3, "", "0")), (sku(3), 0.0, 0))
		self.assertEqual(rsr.case_price_row(_item(4, "n/a", "lots")), (sku(4), 0.0, 0))
		self.assertEqual(rsr.case_price_row({"SKU": sku(5)}), (sku(5), 0.0, 0))

	def test_pages_by_what_each_page_returned(self):
		session = _Session([_item(n, "1.00", "2") for n in range(1, 6)], cap=2)
		rows = rsr.fetch_case_prices(_client(session))
		self.assertEqual([r[0] for r in rows], [sku(n) for n in range(1, 6)])
		self.assertEqual([b["Offset"] for b in session.bodies], [0, 2, 4])
		self.assertTrue(all(b["Username"] == "D1" for b in session.bodies))   # dealer account

	def test_a_short_or_empty_book_is_refused(self):
		with self.assertRaises(sync.FeedFormatError):
			rsr.fetch_case_prices(_client(_Session([_item(1)], total=3)))
		with self.assertRaises(sync.FeedFormatError):
			rsr.fetch_case_prices(_client(_Session([])))
		with self.assertRaises(sync.FeedUnavailable):
			rsr.fetch_case_prices(_client(_Session([_item(n) for n in range(1, 6)], cap=2,
				fail_at=2)))


class TestApiClientChoice(unittest.TestCase):
	def _config(self, **over):
		base = dict(api_base_url="https://rsr.invalid", pos_indicator="I", dealer_account="D1",
			dealer_password="pw", fulfillment_account="", fulfillment_password="",
			api_enabled=True)
		return RSRConfig(**{**base, **over})

	def test_the_shipped_driver_reads_rsr_settings(self):
		driver = rsr.RsrDriver(code=TCODE)
		for over, want in (({}, True), ({"api_enabled": False}, False),
				({"dealer_password": ""}, False), ({"dealer_account": ""}, False)):
			with mock.patch.object(RSRConfig, "from_settings", return_value=self._config(**over)):
				self.assertEqual(isinstance(driver._api_client(), RSRClient), want, over)

	def test_a_driver_over_a_fake_feed_never_reaches_the_live_api(self):
		with mock.patch.object(RSRConfig, "from_settings") as settings:
			self.assertIsNone(rsr.RsrDriver(code=TCODE, transport=object())._api_client())
		settings.assert_not_called()


def _case(s):
	cost, per_case = frappe.db.sql("""SELECT case_cost, units_per_case FROM dc_offer
		WHERE distributor = %s AND sku = %s""", (TCODE, s))[0]
	return (float(cost), int(per_case))


class TestCasePriceLane(_RsrLaneBase):
	SOURCE = f"{TCODE}_case_price"

	def setUp(self):
		super().setUp()
		self.session = _Session([
			_item(1, "7.83", "50", "7.99"),      # a case item
			_item(2, "", "0"),                    # not sold by the case
			_item(3, "6.00", "0"),                # a price but no case size
			_item(99, "1.00", "10"),              # a SKU this catalog does not carry
		])
		self.client = _client(self.session)
		self.driver = sync.register(rsr.RsrDriver(code=TCODE, transport=self.transport,
			items_client=self.client))
		sync.run_lane(TCODE, "catalog")

	def test_writes_only_the_case_columns_and_moves_no_change_seq(self):
		seqs = dict(frappe.db.sql("SELECT sku, change_seq FROM dc_offer WHERE distributor = %s",
			(TCODE,)))
		out = sync.run_lane(TCODE, "case_price")
		self.assertEqual(out, {"updated": 1, "total": 4})
		self.assertEqual(_case(sku(1)), (7.83, 50))
		self.assertEqual((_case(sku(2)), _case(sku(3))), ((0, 0), (0, 0)))
		self.assertEqual(dict(frappe.db.sql("SELECT sku, change_seq FROM dc_offer "
			"WHERE distributor = %s", (TCODE,))), seqs)
		self.assertEqual(_runs()[-1], (self.SOURCE, "success", ""))
		row = LocalCatalog().rows(TCODE, [sku(1), sku(2)])
		self.assertEqual((row[sku(1)]["case_cost"], row[sku(1)]["units_per_case"]), (7.83, 50))
		self.assertIsInstance(row[sku(1)]["case_cost"], float)
		self.assertEqual((row[sku(2)]["case_cost"], row[sku(2)]["units_per_case"]), (0.0, 0))
		# the catalog lane's reload leaves them alone
		self.transport.files["catalog"] = catalog_text(range(1, 13))
		sync.run_lane(TCODE, "catalog", force=True)
		self.assertEqual(_case(sku(1)), (7.83, 50))

	def test_daily_gate_and_a_snapshot_that_drops_a_case_price(self):
		sync.run_lane(TCODE, "case_price")
		self.session.bodies.clear()
		self.assertEqual(sync.run_lane(TCODE, "case_price"), sync.NOT_DUE)
		self.assertEqual(self.session.bodies, [])
		_age_runs(self.SOURCE, 25)
		self.session.items[0] = _item(1, "", "0")
		self.assertEqual(sync.run_lane(TCODE, "case_price"), {"updated": 1, "total": 4})
		self.assertEqual(_case(sku(1)), (0, 0))

	def test_skipped_without_a_run_when_the_api_is_not_set_up(self):
		sync.register(rsr.RsrDriver(code=TCODE, transport=self.transport))
		self.assertEqual(sync.run_lane(TCODE, "case_price", skip_schedule=True), sync.NOT_DUE)
		self.assertNotIn(self.SOURCE, [r[0] for r in _runs()])

	def test_deferred_in_the_maintenance_window(self):
		self.client._now_et = lambda: datetime(2026, 10, 28, 4, 10,
			tzinfo=ZoneInfo("America/New_York"))
		self.assertEqual(sync.run_lane(TCODE, "case_price", skip_schedule=True), sync.NOT_DUE)
		self.assertEqual(self.session.bodies, [])
		self.assertNotIn(self.SOURCE, [r[0] for r in _runs()])

	def test_a_partial_read_fails_the_lane_and_keeps_the_last_prices(self):
		sync.run_lane(TCODE, "case_price")
		self.session.items[0] = _item(1, "", "0")
		self.session.total = 10   # RSR says 10, sends 4
		self.assertIsNone(sync.run_lane(TCODE, "case_price", skip_schedule=True))
		self.assertEqual(_runs()[-1], (self.SOURCE, "failed", "FeedFormatError"))
		self.assertEqual(_case(sku(1)), (7.83, 50))

	def test_a_lock_skip_records_nothing(self):
		other = self._other_connection()
		self.assertEqual(other.sql("SELECT GET_LOCK(%s, 0)", (store.lock_name(TCODE),))[0][0], 1)
		try:
			out = sync.run_lane(TCODE, "case_price")
		finally:
			other.sql("SELECT RELEASE_LOCK(%s)", (store.lock_name(TCODE),))
		self.assertEqual(out, store.LOCK_SKIPPED)
		self.assertNotIn(self.SOURCE, [r[0] for r in _runs()])
