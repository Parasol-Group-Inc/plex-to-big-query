# Customer addresses (ship-to / bill-to) from Plex

Jennilyn asked on 2026-12-09 for the customers' ship-to addresses from Plex, and which type each
address is. Since that day every Plex customer address is in BigQuery as
`customer_addresses_report` (PlexProd and PlexTest), one row per address, with its type.
Business doc: [reports/customer_addresses_report.md](reports/customer_addresses_report.md).
Rule: CUST-04 in [hub/business_rules.json](hub/business_rules.json).

## Contents

- [Where the addresses live in Plex](#where-the-addresses-live-in-plex)
- [The type is five flags, not one column](#the-type-is-five-flags-not-one-column)
- [How to query it](#how-to-query-it)
- [How it is built](#how-it-is-built)
- [What it looked like on day one](#what-it-looked-like-on-day-one)
- [How it was verified](#how-it-was-verified)
- [Countries: missing, and do they matter?](#countries-missing-and-do-they-matter)
- [Repaired and inferred columns](#repaired-and-inferred-columns)
- [Things that bite](#things-that-bite)
- [Related](#related)

## Where the addresses live in Plex

| Source | What it holds | Used here |
|---|---|---|
| ODBC `Common_v_Customer_Address` | every address of every customer: code, name, street, city, state, zip, `Country_Key`, phone, email, shipping instructions, the five type flags, `Active`, `Bill_To_Address_No` (125 columns) | yes, extracted as `raw_Common_v_Customer_Address` |
| ODBC `Common_v_Country` | `Country_Key` → country name (266 rows) | yes, `raw_Common_v_Country` |
| ODBC `Common_v_Customer` | the customer: code, name, status | yes, already extracted (`raw_Common_v_Customer`) |
| ODBC `Common_v_Customer_Address_Type` | an optional classification per address (`Customer_Address_Type_Key`, e.g. warehouse / customer return) | no: it is not the ship-to / bill-to type and would be confused with it |
| REST API `GET /mdm/v1/customers/{id}/addresses` | the same addresses, with flags `shipTo`, `billTo`, `remitTo`, `quoteTo`, `soldTo` and a `country` name | only to verify |
| ODBC `Sales_v_PO.Customer_Address_No` | the ship-to address of each sales order | not joined yet; join on `customer_address_no` to see which address an order ships to |

## The type is five flags, not one column

Plex marks each address with five independent yes/no flags: **Ship To, Bill To, Remit To, Quote To,
Sold To**. One address can carry several. There is no single "type" value to pull.

The usual shape, from 60 random active PROD customers through the API on 2026-12-09:

| Flags on the address | Addresses |
|---|---|
| Bill To + Remit To | 59 |
| Ship To + Quote To | 58 |
| Ship To + Bill To + Remit To + Quote To (one address does everything) | 2 |
| other mixes | 3 |

58 of the 60 customers had exactly one bill-to; 2 had two. So:

- the view keeps the flags as booleans `is_ship_to`, `is_bill_to`, `is_remit_to`, `is_quote_to`,
  `is_sold_to`: **filter on these**;
- `address_types` spells them out ("Ship To, Quote To") for reading only;
- an address that is both ship-to and bill-to appears in both a ship-to list and a bill-to list. That is
  correct, not a duplicate.

A ship-to can name the bill-to it invoices to (`Bill_To_Address_No`); the view shows that address's code as
`bill_to_address_code`. Few addresses use it (5 in TEST).

## How to query it

```sql
-- Every active ship-to address of active customers
SELECT customer_code, customer_name, address_code, address, city, state, zip, country
FROM `voxdatalake.PlexProd.customer_addresses_report`
WHERE is_ship_to AND address_active AND customer_status = 'Active'
ORDER BY customer_code, address_code;

-- Each customer's billing address
SELECT customer_code, customer_name, address_code, address, city, state, zip
FROM `voxdatalake.PlexProd.customer_addresses_report`
WHERE is_bill_to AND address_active;
```

## How it is built

- **Pipeline:** Sales Orders (`reports/sales_orders.yaml` and `reports/test/sales_orders.yaml`, both 31
  extractions). Refreshes with it: prod 1 PM / 6 PM / 11 PM probes + 4 AM full on weekdays, test nightly.
- **Extractions:** `Common_v_Customer_Address` (probe `Last_Updated`, `Add_Date`, `Customer_Address_No`;
  paged by `Customer_Address_No`, 1,000 a page) and `Common_v_Country` (probe and page on `Country_Key`).
- **View SQL:** `reports/sql/customer_addresses_view.sql`, uploaded by Terraform
  (`google_storage_bucket_object.customer_addresses_view_sql`).
- **Joins:** customer on `Customer_No`; country on `Country_Key`; the bill-to on `Bill_To_Address_No` within
  the same customer. All `SAFE_CAST(... AS INT64)` on both sides (CLAUDE.md).
- Inactive addresses and inactive customers are kept and flagged (`address_active`, `customer_status`).

## What it looked like on day one

PlexTest, 2026-12-09:

| Measure | Count |
|---|---|
| addresses | 8,201 |
| customers with an address | 4,122 |
| ship-to | 4,117 |
| bill-to | 4,139 |
| both ship-to and bill-to | 58 |
| active addresses | 8,200 |
| no country set | 7,196 |
| a named bill-to | 5 |

PlexProd: see [Prod run](#prod-run).

## How it was verified

1. **Columns:** every column the SQL reads exists in `catalog/full_schema_catalog.csv`.
2. **First TEST run (2026-12-09 18:02 UTC, `plex-etl-sales-orders-test-854fs`):** `31 extraction(s)`, 8,201
   addresses and 266 countries extracted, but the **view failed** (see Things that bite) while the job
   exited 0. Fixed the same day.
3. **Fixed SQL against PlexTest, compared with Plex TEST's REST API:** 150 random customers, 303 addresses,
   **0 differences** in the five flags, street, city, state, zip, country and active. 2 API customers have no
   row (ESTA2, FLOR2): they have no addresses in Plex.
4. **Timestamp:** On Demand Fulfillment / West Jordan reads `2025-04-30 17:55:55.8` in the view and
   `2025-04-30T23:55:55.8Z` in the API: the same moment, Mountain vs UTC.
5. **Prod:** see [Prod run](#prod-run).

### Prod run

- **2026-12-09 18:23 UTC, `plex-etl-sales-orders-9p6sp`** (after the fix, deploy `2026-12-09T1815Z`): 8,201
  addresses extracted, `Created/replaced BigQuery view voxdatalake.PlexProd.customer_addresses_report`, 8,201 rows.
  Prod and test held the same addresses that day.
- **Compared with Plex PROD's REST API:** 150 random customers, 297 addresses, **0 differences**. 3 API
  customers have no row: ESTA2 and FLOR2 have no addresses; PODSK was created in Plex at 17:56 UTC (addresses 18:01), after ODBC's
  last refresh (ODBC is a copy refreshed about every 4 h), so it arrives with the next refresh.
- The test job was re-run first (`8,201` rows in `PlexTest.customer_addresses_report`) and prod started only
  after that passed.

## Countries: missing, and do they matter?

**Short answer: the countries that matter are already there.** Every address a foreign order shipped to has its
country set. The addresses without one are US addresses or placeholders. Measured on PlexProd, 2026-12-09.

Of the 904 sales orders in Plex (`Sales_v_PO.Customer_Address_No` = the order's ship-to):

| Ship-to country | Customers | Orders |
|---|---|---|
| USA (set) | 155 | 530 |
| none set | 170 | 335 |
| foreign (13 countries: Singapore, Hong Kong, Jamaica, Uganda, Puerto Rico, Sweden, UK, Ecuador, Pakistan, Canada, Lithuania, Dominican Republic) | 17 | 30 |
| set to a country with a blank name | 2 | 7 |

Every active address, by what the address itself shows:

| Country | Addresses | Customers | Addresses used on an order |
|---|---|---|---|
| none set, state is not a US state (mostly no state at all) | 2,853 | 2,588 | 47 |
| placeholder or blank ("TBD", empty) | 2,339 | 2,338 | 26 |
| none set, but the state is a US state | 2,004 | 1,325 | 97 |
| foreign (set) | 753 | 614 | 20 |
| USA (set) | 251 | 180 | 165 |

The ordered-to addresses with no country and no US state are placeholders, not foreign addresses: "FBA",
"TBD", "Customer will arrange pick up", "3PL - customer will supply labels", plus a few US addresses whose
state was lost in the import (Indianapolis 46219, Tampa 33606, Las Vegas 89120). Since 2026-12-09 the view infers
USA where the address proves it: see [Repaired and inferred columns](#repaired-and-inferred-columns).

**The 2026 import damaged addresses beyond the country** (in Plex itself, not our copy):

- US zips lost their leading zero: NJ `07666` reads `7666`, MA `02301` reads `2301`.
- Two-word states were split: the first word went to the end of the city. "Jamaica, New York" became City
  `Jamaica New`, State `York` (148); "Albuquerque, New Mexico" became City `Albuquerque New`, State blank (74
  "New", 49 "North", 18 "South", 4 "Rhode", 2 "West"). "New Lambton Heights, New South Wales" (Australia) has the
  same shape: City `... New South`, State `Wales`.
- About 2,100 addresses lost the state entirely (city and 5-digit zip kept).
- 2,339 active addresses are placeholders ("TBD" or empty).

None of this stops the view from working, but anything that prints or validates addresses (labels, carrier
integrations, tax) should not trust these fields blindly. Fixing it is data entry in Plex: the REST API can update
an address (`PUT /mdm/v1/customers/{id}/addresses/{id}`, tested 11-19), so a reviewed bulk fix is possible if
the business wants it.

## Repaired and inferred columns

Added 2026-12-09 (Emilio). **The raw columns `city`, `state`, `zip`, `country` stay exactly as Plex has them.**
Beside them the view adds repaired copies and says what it changed. Nothing is written back to Plex. Repairs apply
only where Plex's country is blank or USA, so an address Plex marks foreign is never touched.

| Column | What it holds |
|---|---|
| `country_inferred` | Plex's country, else `USA` when the address proves it (below), else NULL |
| `country_source` | `plex`, `inferred from state`, `inferred from zip and city`, or NULL |
| `state_repaired` | the US state code: as entered, rebuilt from a split two-word state, or taken from the zip |
| `city_repaired` | the city without the split state word (`Jamaica New` → `Jamaica`) |
| `zip_repaired` | for US addresses, the zip with its leading zero back (`7666` → `07666`) |
| `address_repairs` | what was changed, e.g. "country inferred from state; zip leading zero restored" |
| `is_placeholder_address` | "TBD", "FBA", pick-up, "will supply labels" or blank, with no city |
| `state_zip_mismatch` | the entered US state disagrees with the zip's state (a typo in Plex) |

**How USA is inferred, strongest first:**

1. **From the state:** the state is a US code (`UT`, `NY`…), or a split two-word state rebuilt from the city
   and confirmed by the zip (`Jamaica New` + `York` → NY; `Albuquerque New` + blank + `87123` → NM; "New"
   is NJ for 07-08, NM for 87-88, NY for 10-14, NH for 030-038; "North" NC 27-28 / ND 58; "South" SC 29 /
   SD 57; "West" WV 24-26; "Rhode" RI 028-029). "New South" + `Wales` is not touched.
2. **From the zip and the city, when there is no usable state:** the zip is a real US zip **and** its city
   matches the address's city. The US zips come from `bigquery-public-data.geo_us_boundaries.zip_codes`
   (Census ZCTA, read at query time, about 2 MB a query). The zip alone is never enough.

**Why not the zip alone:** on PlexProd (12-09), of the 754 addresses Plex marks foreign, 88 have a zip that is
also a valid US zip; only 1 also matches the city. That one (SERE4, Magnolia AR 71753) is a real US address that
Plex marks Colombia; the view keeps Plex's country. Of the 2,149 addresses inferred from the state, the zip's state
agrees for every one that could be checked except PHYT3 ("Hollywood, CA", zip 33019 = Hollywood FL), flagged
`state_zip_mismatch`.

**Result on PlexProd, 2026-12-09 (8,201 addresses):**

| `country_source` | Addresses | Ship-to | Placeholders |
|---|---|---|---|
| `plex` | 1,005 | 346 | 62 |
| `inferred from state` | 2,149 | 961 | 0 |
| `inferred from zip and city` | 1,498 | 30 | 0 |
| none | 3,549 | 2,780 | 2,479 |

So 1,070 real (non-placeholder) addresses are left without a country: a city the zip table names differently (a
suburb, a typo), no zip, or foreign addresses Plex never marked (state `Queensland`, `Victoria`, `NSW`, `Wales`).
Repairs made: 297 states rebuilt from the city, 1,504 states taken from the zip, 187 zip leading zeros restored.

**Deployed and verified 2026-12-09** (deploy `2026-12-09T1844Z`): the test job, then the prod job
(`plex-etl-sales-orders-tccvc`, view created 19:45 UTC, 31 extractions, no errors) built the view with exactly the
numbers above in both datasets. This also confirms the ETL's service account can read the public zip table.
A Plex SQL Developer version (`reports/plex_sql/customer_addresses_view.sql`) carries the flags and the
state-based inference, not the zip + city rule (Plex has no US zip table); not yet run in Plex.

**Known limits:** a ZCTA city is the zip's principal place, so an address in a suburb with the main city's zip
stays uninferred (no wrong answer, just no answer). Puerto Rico (`PR`) counts as USA. A placeholder is detected by
its words, so a new kind of placeholder text ("TBA", "Amazon") is not caught until added.

## Things that bite

- **`Last_Updated` lands as INT64 nanoseconds, in Mountain local time.** `SAFE_CAST(x AS TIMESTAMP)` fails
  outright on INT64 ("Invalid cast from INT64 to TIMESTAMP") and failed the first view create. The view reads it
  with `TIMESTAMP_MICROS(DIV(x, 1000))` as a DATETIME named `last_updated_mt`. Never label it UTC.
- **Most addresses have no country** (7,182 of 8,201, blank in the API too). NULL `country` means "not entered
  in Plex". Use `country_inferred` (and `country_source`) when you need one; the fix in Plex is data entry.
- **`Country_Key` and `Bill_To_Address_No` land as FLOAT** (mostly NULL), the flags as INT64. The SQL casts
  everything, so a type change in a later run does not break it.
- **The API swaps ship-to and bill-to on orders.** On order 785 the API's `shipToAddressId` /
  `billToAddressId` were the reverse of the screen and ODBC
  ([CUSTOMER_NOTES_ON_ORDERS.md](CUSTOMER_NOTES_ON_ORDERS.md)). The address list's own `shipTo` flag is
  right; ODBC's `Sales_v_PO.Customer_Address_No` is the order's ship-to.
- **Shipping Instructions pre-fill an order's Special Instructions**, which print on shippers (tested
  11-19, same doc). The column is in the view so that text can be reviewed per address.
- **The view's job exits 0 even when the view fails.** Check the view itself after a change (CLAUDE.md).

## Related

- [CUSTOMER_NOTES_ON_ORDERS.md](CUSTOMER_NOTES_ON_ORDERS.md): notes, ship-to instructions and orders.
- [CUSTOMER_NOTES_BULK.md](CUSTOMER_NOTES_BULK.md): the customer Note (not an address field).
- `sales_customers_by_rep_report`: which rep covers a customer (join on `customer_code`).
