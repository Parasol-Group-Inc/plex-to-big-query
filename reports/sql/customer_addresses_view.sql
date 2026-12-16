-- customer_addresses_report — every Plex customer address, with its type
--
-- PLACEHOLDERS: {gcp_project} and {dataset} are replaced at runtime.
-- GRAIN: one row per customer address (Common_v_Customer_Address).
-- Asked for by Jennilyn on 2026-12-09: "the ship-to addresses for the
-- customers, and which type each one is". All angles: docs/CUSTOMER_ADDRESSES.md.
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
--
-- REPAIRED COLUMNS (2026-12-09)
-- ─────────────────────────────────────────────────────────────────────────
-- The 2026 import into Plex damaged many addresses, and most have no country.
-- The raw columns (city, state, zip, country) stay exactly as Plex has them;
-- country_inferred and *_repaired sit beside them, and address_repairs says
-- what was changed. Nothing is written back to Plex. Repairs apply only where
-- Plex's country is blank or USA:
--   * a two-word state split into the city: "Jamaica New" + YORK -> NY;
--     "Albuquerque New" + blank -> NM (the zip decides which "New ..." state).
--     "New South" + WALES is New South Wales, Australia: deliberately untouched.
--   * a US zip that lost its leading zero: 7666 -> 07666 (US addresses only).
--   * country_inferred = 'USA' when the (rebuilt) state is a US state code
--     ('inferred from state'), or, with no usable state, when the zip is a real
--     US zip AND its city matches the address's city ('inferred from zip and
--     city', state taken from the zip). Checked 12-09 on PlexProd: of 754
--     addresses Plex marks foreign, 88 have a valid US zip but only 1 also
--     matches the city (SERE4, a real US address Plex marks Colombia).
--     Never inferred from the zip alone.
--   * US zips: bigquery-public-data.geo_us_boundaries.zip_codes (Census ZCTA;
--     city is the principal place, so a suburb's zip may not match: no harm,
--     the address just stays uninferred).
-- is_placeholder_address marks "TBD", "FBA", pick-up and blank addresses.

WITH addr AS (
  SELECT
    a.*,
    SAFE_CAST(a.Customer_No AS INT64)          AS customer_no_i,
    SAFE_CAST(a.Customer_Address_No AS INT64)  AS customer_address_no_i,
    SAFE_CAST(a.Ship_To AS INT64) = 1          AS is_ship_to,
    SAFE_CAST(a.Bill_To AS INT64) = 1          AS is_bill_to,
    SAFE_CAST(a.Remit_To AS INT64) = 1         AS is_remit_to,
    SAFE_CAST(a.Quote_To AS INT64) = 1         AS is_quote_to,
    SAFE_CAST(a.Sold_To AS INT64) = 1          AS is_sold_to,
    co.Country                                 AS country_plex,
    UPPER(TRIM(COALESCE(a.State, '')))         AS st,
    TRIM(COALESCE(a.City, ''))                 AS city_t,
    TRIM(COALESCE(a.Zip, ''))                  AS zip_t,
    REGEXP_EXTRACT(TRIM(COALESCE(a.City, '')), r' (New|North|South|West|Rhode)$') AS split_word,
    -- the zip read as a US zip, if it can be one (4 digits = lost leading zero)
    CASE
      WHEN REGEXP_CONTAINS(TRIM(COALESCE(a.Zip, '')), r'^\d{4}(-\d{4})?$') THEN CONCAT('0', TRIM(a.Zip))
      WHEN REGEXP_CONTAINS(TRIM(COALESCE(a.Zip, '')), r'^\d{5}(-\d{4})?$') THEN TRIM(a.Zip)
    END                                        AS zip_us
  FROM `{gcp_project}.{dataset}.raw_Common_v_Customer_Address` a
  LEFT JOIN `{gcp_project}.{dataset}.raw_Common_v_Country` co
    ON SAFE_CAST(co.Country_Key AS INT64) = SAFE_CAST(a.Country_Key AS INT64)
),

us_zip AS (
  SELECT
    zip_code,
    state_code,
    REPLACE(UPPER(TRIM(REGEXP_REPLACE(city,
      r' (city|town|village|CDP|borough|municipality|city and borough|urban county|unified government|consolidated government|metropolitan government|\(balance\))$',
      ''))), '.', '') AS zip_city
  FROM `bigquery-public-data.geo_us_boundaries.zip_codes`
),

fix AS (
  SELECT
    a.*,
    z.state_code AS zip_state,
    REPLACE(UPPER(REGEXP_REPLACE(a.city_t, r'[.,]', '')), '.', '') = z.zip_city AS zip_city_match,
    a.st IN ('AL','AK','AZ','AR','CA','CO','CT','DE','FL','GA','HI','ID','IL','IN','IA','KS',
             'KY','LA','ME','MD','MA','MI','MN','MS','MO','MT','NE','NV','NH','NJ','NM','NY',
             'NC','ND','OH','OK','OR','PA','RI','SC','SD','TN','TX','UT','VT','VA','WA','WV',
             'WI','WY','DC','PR') AS st_is_us
  FROM addr a
  LEFT JOIN us_zip z ON z.zip_code = LEFT(a.zip_us, 5)
),

fix2 AS (
  SELECT
    a.*,
    -- The US state code: as entered, or rebuilt from a two-word state that
    -- the import split into the city (the zip decides which).
    CASE
      WHEN a.country_plex IS NOT NULL AND a.country_plex != 'USA' THEN NULL
      WHEN a.st_is_us THEN a.st
      WHEN a.split_word = 'New' AND a.st = 'YORK'      THEN 'NY'
      WHEN a.split_word = 'New' AND a.st = 'HAMPSHIRE' THEN 'NH'
      WHEN a.st = '' AND a.split_word IS NOT NULL AND a.zip_us IS NOT NULL THEN CASE
        WHEN a.split_word = 'New'   AND LEFT(a.zip_us, 2) IN ('07', '08')                   THEN 'NJ'
        WHEN a.split_word = 'New'   AND LEFT(a.zip_us, 2) IN ('87', '88')                   THEN 'NM'
        WHEN a.split_word = 'New'   AND LEFT(a.zip_us, 2) IN ('10', '11', '12', '13', '14') THEN 'NY'
        WHEN a.split_word = 'New'   AND LEFT(a.zip_us, 3) BETWEEN '030' AND '038'           THEN 'NH'
        WHEN a.split_word = 'North' AND LEFT(a.zip_us, 2) IN ('27', '28')                   THEN 'NC'
        WHEN a.split_word = 'North' AND LEFT(a.zip_us, 2) = '58'                            THEN 'ND'
        WHEN a.split_word = 'South' AND LEFT(a.zip_us, 2) = '29'                            THEN 'SC'
        WHEN a.split_word = 'South' AND LEFT(a.zip_us, 2) = '57'                            THEN 'SD'
        WHEN a.split_word = 'West'  AND LEFT(a.zip_us, 2) IN ('24', '25', '26')             THEN 'WV'
        WHEN a.split_word = 'Rhode' AND LEFT(a.zip_us, 3) IN ('028', '029')                 THEN 'RI'
      END
    END AS state_rule,
    -- no usable state at all: a real US zip whose city matches the address
    IF((a.country_plex IS NULL OR a.country_plex = 'USA') AND a.zip_city_match,
       a.zip_state, NULL) AS state_from_zip
  FROM fix a
),

fix3 AS (
  SELECT
    a.*,
    COALESCE(a.state_rule, a.state_from_zip) AS state_us,
    CASE
      WHEN a.state_rule IS NOT NULL     THEN 'inferred from state'
      WHEN a.state_from_zip IS NOT NULL THEN 'inferred from zip and city'
    END AS inferred_how
  FROM fix2 a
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

  -- As Plex has them
  a.Address                                         AS address,
  a.City                                            AS city,
  a.State                                           AS state,
  a.Zip                                             AS zip,
  a.County                                          AS county,
  a.country_plex                                    AS country,

  -- Repaired / inferred (the columns above are untouched)
  COALESCE(a.country_plex, IF(a.state_us IS NOT NULL, 'USA', NULL)) AS country_inferred,
  IF(a.country_plex IS NOT NULL, 'plex', a.inferred_how) AS country_source,
  COALESCE(a.state_us, NULLIF(TRIM(a.State), ''))   AS state_repaired,
  IF(a.state_rule IS NOT NULL AND NOT a.st_is_us AND a.split_word IS NOT NULL,
     TRIM(REGEXP_REPLACE(a.city_t, r' (New|North|South|West|Rhode)$', '')),
     NULLIF(a.city_t, ''))                          AS city_repaired,
  IF(a.state_us IS NOT NULL AND a.zip_us IS NOT NULL, a.zip_us, NULLIF(a.zip_t, '')) AS zip_repaired,
  ARRAY_TO_STRING(ARRAY(
    SELECT r FROM UNNEST([
      IF(a.country_plex IS NULL AND a.state_us IS NOT NULL, CONCAT('country ', a.inferred_how), NULL),
      IF(a.state_rule IS NOT NULL AND NOT a.st_is_us, 'state rebuilt from city', NULL),
      IF(a.state_rule IS NULL AND a.state_from_zip IS NOT NULL, 'state taken from zip', NULL),
      IF(a.state_us IS NOT NULL AND a.zip_us IS NOT NULL AND a.zip_us != a.zip_t, 'zip leading zero restored', NULL)
    ]) AS r WHERE r IS NOT NULL
  ), '; ')                                          AS address_repairs,
  (UPPER(TRIM(COALESCE(a.Address, ''))) IN ('', 'TBD', 'FBA')
     OR REGEXP_CONTAINS(UPPER(COALESCE(a.Address, '')), r'PICK ?UP|WILL ARRANGE|WILL SUPPLY LABELS'))
    AND a.city_t = ''                               AS is_placeholder_address,
  -- the entered US state disagrees with the zip's state (a typo, e.g.
  -- "Hollywood, CA" with Florida zip 33019): one of the two is wrong in Plex
  a.st_is_us AND a.zip_city_match AND a.st != a.zip_state AS state_zip_mismatch,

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

FROM fix3 a
LEFT JOIN `{gcp_project}.{dataset}.raw_Common_v_Customer` c
  ON SAFE_CAST(c.Customer_No AS INT64) = a.customer_no_i
LEFT JOIN addr bt
  ON bt.customer_address_no_i = SAFE_CAST(a.Bill_To_Address_No AS INT64)
 AND bt.customer_no_i = a.customer_no_i
