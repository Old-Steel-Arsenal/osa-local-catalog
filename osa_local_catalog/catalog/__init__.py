"""Local distributor catalog — the in-POS alternative to the Data Service's
catalog (``Data Service Settings.catalog_source`` = Local). The core reaches it
through ``provider.py`` only.

The read side (``backend.LocalCatalog``) answers the exact method set and dict
shapes of the core's ``ffl_integrations/tests/catalog_stub.CatalogStub``, so
``remote_catalog._backend()`` can hand it to every consumer unchanged. The write side (``store``) and the sync
framework (``sync``) are ports of the Data Service's store and
its driver base and lane runner to MariaDB and Frappe jobs. Tables are
plain SQL (``schema``), not DocTypes: a feed is tens of thousands of rows written
in bulk.

Distributor drivers live in ``drivers/`` and register in ``sync.DRIVERS`` when
imported (``sync.load_drivers``): RSR, Sports South and Lipsey's.
"""
from __future__ import annotations

from ffl_integrations.distributor.catalog_queue import QUEUE  # noqa: F401 — the worker's queue, declared by the core
