"""Install, migrate and uninstall."""
from __future__ import annotations

import frappe
from frappe import _

from osa_local_catalog import APP


def ensure() -> None:
	"""after_install and after_migrate: the tables, and the worker's queue. A site that ran
	the local catalog while it was part of the core keeps its tables and what is in them."""
	from ffl_integrations.distributor import catalog_queue

	from osa_local_catalog.catalog import schema

	schema.ensure()
	catalog_queue.ensure()


def before_uninstall() -> None:
	"""The tables are copies of the distributors' feeds. Frappe leaves an app's scheduled job
	behind, and it would fail every fifteen minutes until the next migrate."""
	from osa_local_catalog.catalog import schema

	schema.drop()
	frappe.db.delete("Scheduled Job Type", {"method": ("like", f"{APP}.%")})


def disable_notice() -> str:
	return _("A store set to the local catalog has no distributor prices or stock while this is off.")
