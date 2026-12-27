"""What the core asks of the local catalog (``gunshop_local_catalog``; the caller is
``ffl_integrations/distributor/local_catalog.py``). Switched off, there is no provider and
nothing is synced."""
from __future__ import annotations

from ffl_core.extensions import extension_hook

from osa_local_catalog import APP


@extension_hook(APP)
def provider() -> LocalCatalogProvider:
	return LocalCatalogProvider()


@extension_hook(APP)
def tick() -> dict:
	from osa_local_catalog.catalog import sync

	return sync.tick()


class LocalCatalogProvider:
	def backend(self):
		"""The catalog itself: the read methods of the core's ``remote_catalog``."""
		from osa_local_catalog.catalog.backend import LocalCatalog

		return LocalCatalog()

	def status(self) -> dict:
		from osa_local_catalog.catalog import sync

		return sync.status()

	def lane_health(self, house: str) -> dict | None:
		from osa_local_catalog.catalog import sync

		return sync.lane_health(house)

	def sync_now(self, house: str) -> dict:
		from osa_local_catalog.catalog import sync

		return sync.sync_now(house)

	def feed_checks(self, house: str) -> list:
		"""One Test Connection row for the house's feed login; none for a house without a
		feed. A failure is the row's answer. No row carries a credential."""
		check = FEED_CHECKS.get(house)
		if check is None:
			return []
		label, run = check
		try:
			ok, detail = run()
		except Exception as exc:  # noqa: BLE001 — one leg reports, the others still run
			ok, detail = False, str(exc)
		return [{"label": label, "ok": ok, "detail": detail}]

	def credentials_saved(self, house: str) -> None:
		if house == "lipseys":
			from osa_local_catalog.catalog.drivers import lipseys

			lipseys.note_credentials_saved()


def _check_rsr() -> tuple[bool, str]:
	"""Log in and list the feed directory; download nothing."""
	from osa_local_catalog.catalog.drivers import rsr as feed

	creds = feed.credentials()
	if creds is None:
		return False, "The catalog is Local, but RSR Settings › Catalog feed has no FTP username and password."
	info = feed.FtpsTransport(creds).probe()
	return True, f"Logged in; {info['files']} files in {info['directory']}/."


def _check_ss() -> tuple[bool, str]:
	"""Log in and fetch the category list, nothing else."""
	from osa_local_catalog.catalog.drivers import ss as feed

	creds = feed.credentials()
	if creds is None:
		return False, "The catalog is Local, but Sports South Settings has no account number and API password."
	return True, f"Logged in; {feed.InventoryTransport(creds).probe()['categories']} categories."


def _check_lipseys() -> tuple[bool, str]:
	"""Log in with the dealer login and read the pricing feed (a few MB; it proves the
	allowlist on a data call)."""
	from osa_local_catalog.catalog.drivers import lipseys as feed

	if feed.credentials() is None:
		return False, "The catalog is Local, but Lipseys Settings has no dealer email and password."
	items = feed.fetch(feed.PRICING, expect=dict, max_bytes=feed.PRICING_MAX_BYTES,
		deadline_s=feed.PRICING_DEADLINE_S).get("items")
	return True, f"Signed in; {len(items) if isinstance(items, list) else 0} items priced."


FEED_CHECKS = {
	"rsr": ("Catalog feed (FTPS)", _check_rsr),
	"ss": ("Catalog feed (inventory.asmx)", _check_ss),
	"lipseys": ("Catalog feed (dealer login)", _check_lipseys),
}
