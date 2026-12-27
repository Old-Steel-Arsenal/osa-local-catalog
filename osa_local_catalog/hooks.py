# OSA Local Catalog — the distributors' catalogs kept on the store's own server, for a store
# that is not connected to a Data Service. Extracted from ffl_integrations in December 2026.
# First-party: it answers every distributor price, quantity and firearm flag the core reads,
# keeps them in its own SQL tables (a feed is tens of thousands of rows written in bulk), and
# downloads with the logins on the core's distributor settings pages.
app_name = "osa_local_catalog"
app_title = "OSA Local Catalog"
app_publisher = "Old Steel Arsenal"
app_description = "Distributor catalogs from RSR, Sports South and Lipsey's, downloaded with your own accounts and kept on your server."
app_license = "GPL-3.0"
required_apps = ["ffl_core", "ffl_integrations"]

gunshop_extension = {
	"id": "osa_local_catalog",
	"title": "OSA Local Catalog",
	"publisher": "Old Steel Arsenal",
	"publisher_id": "osa",
	"version": "1.0.0",
	"requires_core": ">=2.6.0",
	"requires_extensions": {},
	"permissions": [
		"first_party",
		"scheduler",
		"network:ftp.rsrgroup.com",
		"network:img.rsrgroup.com",
		"network:webservices.theshootingwarehouse.com",
		"network:media.server.theshootingwarehouse.com",
		"network:api.lipseys.com",
		"network:www.lipseyscloud.com",
	],
	"license_required": False,
	"homepage": "https://github.com/Old-Steel-Arsenal/osa-local-catalog",
	"support": "https://github.com/Old-Steel-Arsenal/osa-local-catalog/issues",
	"release_notes": "change_log",
	"disable_notice": "osa_local_catalog.setup.disable_notice",
}

after_install = ["osa_local_catalog.setup.ensure"]
after_migrate = ["osa_local_catalog.setup.ensure"]
before_uninstall = ["osa_local_catalog.setup.before_uninstall"]

gunshop_local_catalog = ["osa_local_catalog.provider.provider"]

# Queues each due feed on the `catalog` worker; does nothing unless Catalog source is Local.
scheduler_events = {"cron": {"*/15 * * * *": ["osa_local_catalog.provider.tick"]}}
