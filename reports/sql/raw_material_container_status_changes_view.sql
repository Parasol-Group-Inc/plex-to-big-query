-- raw_material_container_status_changes_report: every container status change on a
-- Raw Materials part since go-live (2026-10-14), for raw material testing TAT.
-- Requested by Jennilyn 2026-12-02.
--
-- SOURCE: raw_Part_v_Container_Change2 (this pipeline), filtered in Plex to Raw
-- Materials parts and Change_Date >= 2026-10-14. Change2 has one row per change of
-- ANY kind (moves, splits, allocations, master-unit changes ...), each holding the
-- container's full state AFTER that change. It has no "old status" column, and Plex's
-- ODBC rejects window functions (LAG ... OVER: syntax error, tested 12-02), so the
-- raw table keeps every change and this view works out the previous status per
-- container here. Part_v_Container_Change (the other view) is empty since go-live.
--
-- ROWS: one per status change (old_status <> new_status), plus each container's
-- first row since 10-14 (old_status NULL, is_first_record TRUE): its starting status
-- (e.g. Receiving / Quarantine at receipt), which a TAT needs as its start.
-- Filter is_first_record = FALSE for changes only.
--
-- change_date is Plex's wall-clock time (Mountain), as recorded; not converted.
-- Part type is the part's CURRENT type in raw_Part_v_Part, as in the Plex filter.
-- Dedupe: one row per Change_Key, in case a paged pull repeats a row.
WITH chg AS (
  SELECT
    SAFE_CAST(c.Change_Key AS INT64)                         AS change_key,
    c.Serial_No                                              AS serial_no,
    SAFE_CAST(c.Part_Key AS INT64)                           AS part_key,
    SAFE_CAST(c.Lot_Key AS INT64)                            AS lot_key,
    COALESCE(
      DATETIME(TIMESTAMP_MICROS(DIV(SAFE_CAST(CAST(c.Change_Date AS STRING) AS INT64), 1000))),
      SAFE_CAST(CAST(c.Change_Date AS STRING) AS DATETIME),
      DATETIME(SAFE_CAST(CAST(c.Change_Date AS STRING) AS TIMESTAMP))
    )                                                        AS change_date,
    c.Container_Status                                       AS new_status,
    c.Last_Action                                            AS last_action,
    c.Location                                               AS location,
    SAFE_CAST(c.Quantity AS FLOAT64)                         AS quantity,
    SAFE_CAST(c.Change_By AS INT64)                          AS change_by
  FROM `{gcp_project}.{dataset}.raw_Part_v_Container_Change2` AS c
  QUALIFY ROW_NUMBER() OVER (PARTITION BY SAFE_CAST(c.Change_Key AS INT64) ORDER BY c.Serial_No) = 1
),
seq AS (
  SELECT
    chg.*,
    LAG(new_status) OVER (PARTITION BY serial_no ORDER BY change_date, change_key) AS old_status,
    ROW_NUMBER()    OVER (PARTITION BY serial_no ORDER BY change_date, change_key) = 1 AS is_first_record
  FROM chg
)
SELECT
  s.serial_no,
  s.part_key,
  p.Part_No                                                  AS part_no,
  p.Name                                                     AS part_name,
  s.lot_key,
  l.Lot_No                                                   AS lot_no,
  s.change_date,
  s.old_status,
  s.new_status,
  s.is_first_record,
  s.last_action,
  s.location,
  s.quantity,
  s.change_by,
  TRIM(CONCAT(IFNULL(u.First_Name, ''), ' ', IFNULL(u.Last_Name, ''))) AS change_by_name,
  s.change_key
FROM seq AS s
LEFT JOIN `{gcp_project}.{dataset}.raw_Part_v_Part` AS p
  ON SAFE_CAST(p.Part_Key AS INT64) = s.part_key
LEFT JOIN `{gcp_project}.{dataset}.raw_Part_v_Lot` AS l
  ON SAFE_CAST(l.Lot_Key AS INT64) = s.lot_key
LEFT JOIN `{gcp_project}.{dataset}.raw_Plexus_Control_v_Plexus_User` AS u
  ON SAFE_CAST(u.Plexus_User_No AS INT64) = s.change_by
WHERE s.is_first_record OR s.old_status IS DISTINCT FROM s.new_status
