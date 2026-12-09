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

To be filled after the first prod run.

## Things that bite

- **`Last_Updated` lands as INT64 nanoseconds, in Mountain local time.** `SAFE_CAST(x AS TIMESTAMP)` fails
  outright on INT64 ("Invalid cast from INT64 to TIMESTAMP") and failed the first view create. The view reads it
  with `TIMESTAMP_MICROS(DIV(x, 1000))` as a DATETIME named `last_updated_mt`. Never label it UTC.
- **Most addresses have no country** (7,182 of 8,201 in TEST, blank in the API too). NULL `country` means
  "not entered in Plex", most likely USA. Fixing it is data entry in Plex, not SQL.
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
