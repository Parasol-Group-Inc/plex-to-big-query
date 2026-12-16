-- customer_addresses_report — Plex SQL Developer equivalent
-- plex_equivalent_of: reports/sql/customer_addresses_view.sql
-- confidence: medium
-- plex_views: Common_v_Customer_Address, Common_v_Customer, Common_v_Country
-- notes: Type flags, address_types and the state-based USA inference match the BigQuery view. NOT included: the "inferred from zip and city" rule (it needs the Census US zip table, which only BigQuery has), city_repaired and state_zip_mismatch. Every column is alias-qualified (SQL Development rejects unqualified ones).
-- Translated 2026-12-09 from the BigQuery view. Not yet run in Plex SQL Developer.

-- Grain: one row per customer address
SELECT
  c.Customer_Code                                       AS customer_code,
  c.Name                                                AS customer_name,
  a.Customer_Address_Code                               AS address_code,
  a.Customer_Address_Name                               AS address_name,
  a.Ship_To                                             AS is_ship_to,
  a.Bill_To                                             AS is_bill_to,
  a.Remit_To                                            AS is_remit_to,
  a.Quote_To                                            AS is_quote_to,
  a.Sold_To                                             AS is_sold_to,
  STUFF(
      CASE WHEN a.Ship_To  = 1 THEN ', Ship To'  ELSE '' END
    + CASE WHEN a.Bill_To  = 1 THEN ', Bill To'  ELSE '' END
    + CASE WHEN a.Remit_To = 1 THEN ', Remit To' ELSE '' END
    + CASE WHEN a.Quote_To = 1 THEN ', Quote To' ELSE '' END
    + CASE WHEN a.Sold_To  = 1 THEN ', Sold To'  ELSE '' END, 1, 2, '') AS address_types,
  a.Address                                             AS address,
  a.City                                                AS city,
  a.State                                               AS state,
  a.Zip                                                 AS zip,
  co.Country                                            AS country,
  -- USA from the state (BigQuery rule 1). A two-word state split into the
  -- city ("Jamaica New" + York) is rebuilt only for York / Hampshire here.
  CASE
    WHEN co.Country IS NOT NULL THEN co.Country
    WHEN UPPER(LTRIM(RTRIM(a.State))) IN ('AL','AK','AZ','AR','CA','CO','CT','DE','FL','GA','HI','ID','IL','IN','IA','KS',
      'KY','LA','ME','MD','MA','MI','MN','MS','MO','MT','NE','NV','NH','NJ','NM','NY','NC','ND','OH','OK',
      'OR','PA','RI','SC','SD','TN','TX','UT','VT','VA','WA','WV','WI','WY','DC','PR') THEN 'USA'
    WHEN UPPER(LTRIM(RTRIM(a.State))) IN ('YORK', 'HAMPSHIRE') AND RTRIM(a.City) LIKE '% New' THEN 'USA'
  END                                                   AS country_inferred,
  a.Active                                              AS address_active,
  a.Shipping_Instructions                               AS shipping_instructions,
  a.Customer_No                                         AS customer_no,
  a.Customer_Address_No                                 AS customer_address_no,
  a.Last_Updated                                        AS last_updated_mt
FROM Common_v_Customer_Address AS a
LEFT JOIN Common_v_Customer AS c ON c.Customer_No = a.Customer_No
LEFT JOIN Common_v_Country AS co ON co.Country_Key = a.Country_Key
ORDER BY c.Customer_Code, a.Customer_Address_Code;
