-- customer_addresses_report — every Plex customer address, with its type
--
-- PLACEHOLDERS: {gcp_project} and {dataset} are replaced at runtime.
-- GRAIN: one row per customer address (Common_v_Customer_Address).
-- Asked for by Jennilyn on 2026-12-09: "the ship-to addresses for the
-- customers, and which type each one is".
--
-- THE TYPE IS FIVE FLAGS, NOT ONE COLUMN
-- ─────────────────────────────────────────────────────────────────────────
-- Plex marks each address Ship To / Bill To / Remit To / Quote To / Sold To
-- with a 0/1 flag, and one address can carry several. In a sample of 60
-- active customers (Plex REST API, 2026-12-09) the usual shape was one
-- "Bill To + Remit To" address plus one or more "Ship To + Quote To"
-- addresses; 2 customers had a single address that is all four. So:
--   * filter on the booleans (WHERE is_ship_to) to get ship-to addresses;
--   * address_types is a readable label of the same flags, for display only.
-- A ship-to can also name the bill-to it invoices to (Bill_To_Address_No),
-- exposed as bill_to_address_code.
--
-- Inactive addresses and addresses of inactive customers are KEPT, flagged
-- by address_active / customer_status, so nothing disappears silently.

WITH addr AS (
  SELECT
    a.*,
    SAFE_CAST(a.Customer_No AS INT64)          AS customer_no_i,
    SAFE_CAST(a.Customer_Address_No AS INT64)  AS customer_address_no_i,
    SAFE_CAST(a.Ship_To AS INT64) = 1          AS is_ship_to,
    SAFE_CAST(a.Bill_To AS INT64) = 1          AS is_bill_to,
    SAFE_CAST(a.Remit_To AS INT64) = 1         AS is_remit_to,
    SAFE_CAST(a.Quote_To AS INT64) = 1         AS is_quote_to,
    SAFE_CAST(a.Sold_To AS INT64) = 1          AS is_sold_to
  FROM `{gcp_project}.{dataset}.raw_Common_v_Customer_Address` a
)

SELECT
  c.Customer_Code                                   AS customer_code,
  c.Name                                            AS customer_name,
  c.Customer_Status                                 AS customer_status,

  a.Customer_Address_Code                           AS address_code,
  a.Customer_Address_Name                           AS address_name,

  a.is_ship_to,
  a.is_bill_to,
  a.is_remit_to,
  a.is_quote_to,
  a.is_sold_to,
  ARRAY_TO_STRING(ARRAY(
    SELECT t FROM UNNEST([
      IF(a.is_ship_to,  'Ship To',  NULL),
      IF(a.is_bill_to,  'Bill To',  NULL),
      IF(a.is_remit_to, 'Remit To', NULL),
      IF(a.is_quote_to, 'Quote To', NULL),
      IF(a.is_sold_to,  'Sold To',  NULL)
    ]) AS t WHERE t IS NOT NULL
  ), ', ')                                          AS address_types,

  a.Address                                         AS address,
  a.City                                            AS city,
  a.State                                           AS state,
  a.Zip                                             AS zip,
  a.County                                          AS county,
  co.Country                                        AS country,

  a.Phone                                           AS phone,
  a.Email                                           AS email,
  a.Shipping_Instructions                           AS shipping_instructions,
  SAFE_CAST(a.Residential AS INT64) = 1             AS is_residential,
  SAFE_CAST(a.Active AS INT64) = 1                  AS address_active,

  bt.Customer_Address_Code                          AS bill_to_address_code,

  a.customer_no_i                                   AS customer_no,
  a.customer_address_no_i                           AS customer_address_no,
  -- Plex's Last_Updated is Mountain local time; the extract stores it as
  -- nanoseconds since 1970 (INT64), so it is read as a DATETIME in Mountain
  -- time, not a UTC TIMESTAMP (Plex's REST API shows the same moment as UTC).
  COALESCE(
    DATETIME(TIMESTAMP_MICROS(DIV(NULLIF(SAFE_CAST(CAST(a.Last_Updated AS STRING) AS INT64), 0), 1000))),
    DATETIME(SAFE_CAST(CAST(a.Last_Updated AS STRING) AS TIMESTAMP))
  )                                                 AS last_updated_mt

FROM addr a
LEFT JOIN `{gcp_project}.{dataset}.raw_Common_v_Customer` c
  ON SAFE_CAST(c.Customer_No AS INT64) = a.customer_no_i
LEFT JOIN `{gcp_project}.{dataset}.raw_Common_v_Country` co
  ON SAFE_CAST(co.Country_Key AS INT64) = SAFE_CAST(a.Country_Key AS INT64)
LEFT JOIN addr bt
  ON bt.customer_address_no_i = SAFE_CAST(a.Bill_To_Address_No AS INT64)
 AND bt.customer_no_i = a.customer_no_i
