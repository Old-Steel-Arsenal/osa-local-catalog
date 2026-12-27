"""The shipped local-catalog drivers. Importing this package registers each one
in ``sync.DRIVERS`` (``sync.load_drivers`` does it for every entry point)."""
from osa_local_catalog.catalog.drivers import lipseys  # noqa: F401 — registers "lipseys"
from osa_local_catalog.catalog.drivers import rsr  # noqa: F401 — registers "rsr"
from osa_local_catalog.catalog.drivers import ss  # noqa: F401 — registers "ss"
