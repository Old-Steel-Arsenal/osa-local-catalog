# OSA Local Catalog

An [OpenGunstore](https://github.com/Old-Steel-Arsenal/opengunstore) extension that keeps the distributors' catalogs on the store's own server. It is for a store that is not connected to a Data Service. It downloads the RSR, Sports South and Lipsey's feeds with the store's own dealer accounts.

A store connected to a Data Service does not need it.

## For the counter

Distributor products, prices and stock show on Create Order, Distributor Orders and Price Hub, the same as with a Data Service.

## For the manager

1. **Install** under Settings → Extensions: upload the zip of a release, or enter this repository's address and a tag. OpenGunstore 2.6.0 or later.
2. **Start the worker.** Set `COMPOSE_PROFILES=catalog` in `deploy/prod/.env`, then run `./deploy/prod/up.sh up -d --no-deps queue-catalog`. Without Docker, run `bench worker --queue catalog`.
3. **Enter the logins.** RSR: RSR Settings › Catalog feed. Sports South and Lipsey's use the accounts already on their settings pages.
4. **Switch over.** Set Data Service Settings › Catalog source to **Local**. This is for a new store: one that already reads a Data Service cannot switch.

The Distributors page shows when each feed last ran. **Sync now** runs a distributor's feeds at once (System Manager).

| It connects to | For | What is sent |
|---|---|---|
| `ftp.rsrgroup.com` | RSR's product, quantity and restriction files | The FTP login |
| `webservices.theshootingwarehouse.com` | Sports South's catalog | The account number and API password |
| `api.lipseys.com` | Lipsey's catalog, prices and quantities | The dealer email and password |
| `img.rsrgroup.com`, `media.server.theshootingwarehouse.com`, `www.lipseyscloud.com` | Product pictures | Nothing; the browser loads them |

What each feed needs, and how firearms are told from accessories: [docs/feeds.md](docs/feeds.md).

Switched off, nothing syncs and a store set to **Local** shows no distributor prices. Uninstalling deletes the downloaded catalogs; the feeds fill them again after a new install.

A store that ran the local catalog while it was part of OpenGunstore keeps its catalog: install the extension after the upgrade to 2.6.0.

There is no **Update** button without a Data Service. To upgrade, upload the new release.

## For developers

- The core asks for the catalog through the first-party hook `gunshop_local_catalog` (`provider.py`); its side is `ffl_integrations/distributor/local_catalog.py`.
- `catalog/backend.py` answers the reads, `catalog/store.py` writes, `catalog/sync.py` runs the feeds, `catalog/drivers/` holds one distributor each. Data is in six `dc_*` SQL tables, not DocTypes: a feed writes tens of thousands of rows at once.
- It uses the core's distributor API clients and settings pages, and `catalog_queue` for the worker's queue.
- The catalog answers the same contract as a Data Service: OpenGunstore's `docs/catalog-api`. The tests run its conformance check.
- From an OpenGunstore checkout with its dev stack up: `make ext-test ID=osa_local_catalog DIR=<this folder>` runs the tests, the lint and the API docs check.

GPL-3.0, like OpenGunstore.
