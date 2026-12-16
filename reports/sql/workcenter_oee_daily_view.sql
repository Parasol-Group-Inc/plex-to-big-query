-- workcenter_oee_daily_report — OEE per work center per day, from Plex alone (DRAFT, 2026-12-14)
--
-- WHY: Jennilyn asked Conperio (12-02, 12-07) for the OEE data A&O collects, for our
-- dashboards. A&O's data stays on its own server (Auto Record Production is off), so this
-- is the Plex-only version: what Plex already knows from the statuses operators set on the
-- Control Panel and the production they record. It is only as accurate as those status
-- entries; sensors writing the statuses (A&O into Plex) or the A&O endpoint
-- (deploy/ao_ingest/) would make it automatic. docs/reports/workcenter_oee_daily_report.md.
--
-- OEE = availability x performance x quality, the standard definition and Plex's own:
--   availability = operating hours / planned production hours
--   performance  = ideal hours (each record's quantity / its Standard_Production_Rate) / operating hours
--   quality      = good quantity / all quantity recorded (good + rejected)
--
-- HOURS come from Part_v_Workcenter_Log (one row per status interval, Log_Hours long) and
-- each status's own Plex flags in Part_v_Workcenter_Status (extracted since 2026-12-14):
--   planned   = Planned_Production_Time; if Plex has no status flagged that way, every
--               status except Off_Status
--   operating = Operating_Time; if none flagged, Production_Status
-- The hours are also split by kind (production / setup / downtime / idle / off / other)
-- so the dashboard can show where the time went. `flags_source` says which rule was used.
-- An interval is dated by its start (Mountain), so one that runs past midnight counts
-- whole on its first day.
--
-- RATES: Part_v_Approved_Workcenter.Standard_Production_Rate is pieces per HOUR (checked
-- 12-14: Encapsulation 176,400/h; ideal hours from rates came to 83-95% of the hours on
-- the production status for Encapsulation 7/2/1 in the week of 12-07). Owned by
-- part_routing; read here as a shared table. A record whose part/operation/workcenter has
-- no rate adds no ideal hours and is counted in `qty_without_rate`.
--
-- SCRAP: Rejected = 0 is good, anything else is scrap (business rule "Good output versus
-- scrap"). The 5/9-part Bottling rule is NOT applied: it is about crediting production to
-- departments, not about how long a machine ran.
--
-- Not re-extracted — bq_view entry in reports/work_orders.yaml.
-- PLACEHOLDERS: {gcp_project} and {dataset} are replaced at runtime.
-- GRAIN: one row per work center per Mountain date with logged hours or production.
--
-- DATA SOURCE LABEL (2026-11-10): built on part_production_current, so every row carries
-- data_source, data_as_of and data_label for report group 'production'.

SELECT __b.*, __src.data_source, __src.data_as_of, __src.data_label
FROM (
WITH st AS (
  SELECT
    SAFE_CAST(s.Workcenter_Status_Key AS INT64) AS status_key,
    TRIM(s.Description)                         AS status,
    LOWER(CAST(s.Planned_Production_Time AS STRING)) IN ('1', '-1', 'true') AS planned_flag,
    LOWER(CAST(s.Operating_Time AS STRING))          IN ('1', '-1', 'true') AS operating_flag,
    LOWER(CAST(s.Production_Status AS STRING))       IN ('1', '-1', 'true') AS is_production,
    LOWER(CAST(s.Setup_Status AS STRING))            IN ('1', '-1', 'true') AS is_setup,
    LOWER(CAST(s.Downtime_Status AS STRING))         IN ('1', '-1', 'true') AS is_downtime,
    LOWER(CAST(s.Idle_Status AS STRING))             IN ('1', '-1', 'true') AS is_idle,
    LOWER(CAST(s.Off_Status AS STRING))              IN ('1', '-1', 'true') AS is_off
  FROM `{gcp_project}.{dataset}.raw_Part_v_Workcenter_Status` s
),
flags AS (
  SELECT LOGICAL_OR(planned_flag) AS has_planned, LOGICAL_OR(operating_flag) AS has_operating FROM st
),
lg AS (
  SELECT
    SAFE_CAST(l.Workcenter_Key AS INT64) AS workcenter_key,
    COALESCE(
      DATE(TIMESTAMP_MICROS(DIV(NULLIF(SAFE_CAST(CAST(l.Log_Date AS STRING) AS INT64), 0), 1000))),
      NULLIF(SAFE_CAST(CAST(l.Log_Date AS STRING) AS DATE), DATE '1970-01-01'),
      NULLIF(DATE(SAFE_CAST(CAST(l.Log_Date AS STRING) AS TIMESTAMP)), DATE '1970-01-01')
    ) AS d,
    COALESCE(SAFE_CAST(l.Log_Hours AS FLOAT64), 0) AS h,
    st.*
  FROM `{gcp_project}.{dataset}.raw_Part_v_Workcenter_Log` l
  LEFT JOIN st ON st.status_key = SAFE_CAST(l.Workcenter_Status_Key AS INT64)
),
hours AS (
  SELECT
    lg.workcenter_key, lg.d,
    SUM(IF(IF(f.has_planned, lg.planned_flag, NOT COALESCE(lg.is_off, FALSE)), lg.h, 0)) AS planned_hours,
    SUM(IF(IF(f.has_operating, lg.operating_flag, lg.is_production), lg.h, 0))         AS operating_hours,
    SUM(IF(lg.is_production, lg.h, 0)) AS production_hours,
    SUM(IF(lg.is_setup, lg.h, 0))      AS setup_hours,
    SUM(IF(lg.is_downtime, lg.h, 0))   AS downtime_hours,
    SUM(IF(lg.is_idle, lg.h, 0))       AS idle_hours,
    SUM(IF(lg.is_off, lg.h, 0))        AS off_hours,
    SUM(IF(NOT (COALESCE(lg.is_production, FALSE) OR COALESCE(lg.is_setup, FALSE) OR COALESCE(lg.is_downtime, FALSE)
                OR COALESCE(lg.is_idle, FALSE) OR COALESCE(lg.is_off, FALSE)), lg.h, 0)) AS other_hours,
    SUM(IF(lg.status_key IS NULL, lg.h, 0)) AS unknown_status_hours,
    SUM(lg.h) AS logged_hours,
    STRING_AGG(DISTINCT lg.status, ', ' ORDER BY lg.status) AS statuses,
    IF(f.has_planned AND f.has_operating, 'plex flags', 'fallback: production status / not off') AS flags_source
  FROM lg CROSS JOIN flags f
  WHERE lg.d IS NOT NULL
  GROUP BY lg.workcenter_key, lg.d, f.has_planned, f.has_operating
),
pr AS (
  SELECT
    SAFE_CAST(p.Workcenter_Key AS INT64) AS workcenter_key,
    COALESCE(
      DATE(TIMESTAMP_MICROS(DIV(NULLIF(SAFE_CAST(CAST(p.Record_Date AS STRING) AS INT64), 0), 1000))),
      NULLIF(SAFE_CAST(CAST(p.Record_Date AS STRING) AS DATE), DATE '1970-01-01'),
      NULLIF(DATE(SAFE_CAST(CAST(p.Record_Date AS STRING) AS TIMESTAMP)), DATE '1970-01-01')
    ) AS d,
    SAFE_CAST(p.Quantity AS FLOAT64) AS q,
    COALESCE(SAFE_CAST(p.Rejected AS INT64), 0) != 0 AS rejected,
    NULLIF(SAFE_CAST(aw.Standard_Production_Rate AS FLOAT64), 0) AS rate
  FROM `{gcp_project}.{dataset}.part_production_current` p
  LEFT JOIN `{gcp_project}.{dataset}.raw_Part_v_Approved_Workcenter` aw
    ON SAFE_CAST(aw.Part_Operation_Key AS INT64) = SAFE_CAST(p.Part_Operation_Key AS INT64)
   AND SAFE_CAST(aw.Workcenter_Key AS INT64) = SAFE_CAST(p.Workcenter_Key AS INT64)
),
output AS (
  SELECT
    workcenter_key, d,
    SUM(IF(rejected, 0, q)) AS good_qty,
    SUM(IF(rejected, q, 0)) AS scrap_qty,
    SUM(q)                  AS total_qty,
    SUM(q / rate)           AS ideal_hours,
    SUM(IF(rate IS NULL, q, 0)) AS qty_without_rate
  FROM pr
  WHERE d IS NOT NULL
  GROUP BY workcenter_key, d
),
j AS (
  SELECT
    COALESCE(h.workcenter_key, o.workcenter_key) AS workcenter_key,
    COALESCE(h.d, o.d) AS production_date,
    h.* EXCEPT (workcenter_key, d),
    o.* EXCEPT (workcenter_key, d)
  FROM hours h
  FULL OUTER JOIN output o ON o.workcenter_key = h.workcenter_key AND o.d = h.d
)
SELECT
  j.production_date,
  wc.Name             AS workcenter,
  wc.Workcenter_Group AS workcenter_group,
  j.workcenter_key,
  ROUND(SAFE_DIVIDE(j.operating_hours, j.planned_hours), 4) AS availability,
  ROUND(SAFE_DIVIDE(j.ideal_hours, j.operating_hours), 4)   AS performance,
  ROUND(SAFE_DIVIDE(j.good_qty, j.total_qty), 4)            AS quality,
  ROUND(SAFE_DIVIDE(j.operating_hours, j.planned_hours)
        * SAFE_DIVIDE(j.ideal_hours, j.operating_hours)
        * SAFE_DIVIDE(j.good_qty, j.total_qty), 4)          AS oee,
  ROUND(j.planned_hours, 2)        AS planned_hours,
  ROUND(j.operating_hours, 2)      AS operating_hours,
  ROUND(j.ideal_hours, 2)          AS ideal_hours,
  ROUND(j.production_hours, 2)     AS production_hours,
  ROUND(j.setup_hours, 2)          AS setup_hours,
  ROUND(j.downtime_hours, 2)       AS downtime_hours,
  ROUND(j.idle_hours, 2)           AS idle_hours,
  ROUND(j.off_hours, 2)            AS off_hours,
  ROUND(j.other_hours, 2)          AS other_hours,
  ROUND(j.unknown_status_hours, 2) AS unknown_status_hours,
  ROUND(j.logged_hours, 2)         AS logged_hours,
  j.good_qty, j.scrap_qty, j.total_qty, j.qty_without_rate,
  j.statuses,
  j.flags_source,
  -- A day with output but no logged hours (or the reverse) cannot give a full OEE.
  (j.logged_hours IS NULL) AS no_status_log,
  (j.total_qty IS NULL)    AS no_production
FROM j
LEFT JOIN `{gcp_project}.{dataset}.raw_Part_v_Workcenter` wc
  ON SAFE_CAST(wc.Workcenter_Key AS INT64) = j.workcenter_key
) AS __b
LEFT JOIN (
  SELECT f.data_source, f.data_as_of, f.data_label
  FROM `{gcp_project}.PlexOps.data_freshness` AS f
  WHERE f.dataset = '{dataset}' AND f.report_group = 'production'
) AS __src ON TRUE
