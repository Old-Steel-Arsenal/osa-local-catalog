# The feeds

Allow 2 GB of memory and 2 GB of disk on top of the OpenGunstore stack. The schedule of each feed and the checks that refuse a short or damaged file are in `catalog/sync.py` and `catalog/drivers/`.

Test Connection on a distributor's card adds a catalog-feed row. **Sync now** queues all of a house's feeds and skips no check.

## Firearm flag and product class

The rules copy the Data Service's, with deliberate differences that are all stricter:

- FFL-flagged receivers in RSR's upper and conversion-kit departments are firearms, also a lower sold with parts, a buffer or an upper.
- An RSR row with a blank or unknown department is FFL-required.
- There is no antique list, so every Lipsey's Muzzleloader and Revolver is FFL-required, and a black-powder gun that Sports South flags stays FFL-required. RSR's Black Powder Firearms department is not FFL-required.

### RSR

They copy the Data Service's own RSR rules. RSR's inventory file has no FFL column, so the flag is the FFL column of RSR's department table, the one already shipped as the core's `ffl_integrations/setup/rsr_seed.DEPARTMENTS` and seeded by the Data Service in the same form: Handguns (01), Used Handguns (02), Used Long Guns (03), Sporting Long Guns (05), SOTS (06) and the three upper/conversion-kit departments (41, 42, 43) are FFL-required; every other listed department, Black Powder Firearms (07) included, is not. A department number RSR adds later, or a row with no department, is FFL-required (stricter than the Data Service, which treats it as not FFL). The product class is the RSR branch of the Data Service's class rule (`catalog/drivers/rsr_feed.product_class`): the department decides (06 NFA; 01/02 Handgun; 03/05 Long Gun; 18 Ammunition; 41/42/43 Gun Parts; 32/34 Gun Parts; anything else FFL-required Other Firearm, otherwise Accessory), and the title only marks an FFL-required row NFA when it names an SBR, SBS, suppressor or silencer (not a "suppressor ready" gun, a threaded or barrel item, or an upper). An upper (41/42/43) is therefore FFL-required Gun Parts: it ships only to a dealer, never to a buyer's door. An FFL-required row of those three departments whose title names a receiver, a frame, a barreled action or a lower (sold with parts, a buffer or an upper too) is Other Firearm instead, or NFA when the title also names an NFA item, which is stricter than the Data Service. The department name is stored for facets. The inventory file writes every column, quantity included, on each 2-hourly run, and the 15-minute quantity lane moves the quantity in between; an Allocated, Deleted or discontinued offer always reads 0.
