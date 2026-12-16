-- PlexOps.refresh_data_freshness(ds): rebuilds the ds rows of PlexOps.data_freshness_facts
-- (since 2026-12-02, docs/reports/data_freshness.md). The facts are what data_freshness used to
-- compute on every read: the newest change ODBC delivered per report group (MAX over 4 raw
-- tables), when the ETL last rewrote each group's raw table, and when the screens were last read
-- (live_* tables). Reading those 15 tables cost 150 MiB per read of data_freshness (BigQuery
-- bills at least 10 MiB per table), and 16 reports read it: ~2,200 reads, ~320 GiB a week.
--
-- Cheap when nothing changed: it first compares the inputs' last_modified_time (table metadata)
-- with the inputs_modified_at it stored last time, and returns without reading any table when
-- they match. So every writer can CALL it after writing, and the watchdog CALLs it every pass
-- as a safety net:
--   main.py       after a run rewrote one of the 4 raw tables (before its views and digest)
--   screen_recon  after it loads or empties live_* (PlexProd)
--   watchdog.py   every pass (PlexProd), in case a writer's CALL failed
DECLARE inputs_at TIMESTAMP;
DECLARE have_at TIMESTAMP;

IF ds NOT IN ('PlexProd', 'PlexTest') THEN
  RAISE USING MESSAGE = CONCAT('refresh_data_freshness: unknown dataset ', IFNULL(ds, 'NULL'));
END IF;

EXECUTE IMMEDIATE REPLACE("""
  SELECT TIMESTAMP_MILLIS(MAX(last_modified_time)) FROM `${project}.{ds}.__TABLES__`
  WHERE table_id IN ('raw_Sales_v_PO', 'raw_Sales_v_Shipper', 'raw_Accounting_v_AR_Invoice',
                     'raw_Part_v_Production', 'live_order_releases', 'live_shipper_history',
                     'live_shipping_revenue', 'live_production')""", '{ds}', ds)
  INTO inputs_at;

SET have_at = (SELECT MIN(inputs_modified_at) FROM `${project}.PlexOps.data_freshness_facts`
               WHERE dataset = ds);

IF have_at IS NOT NULL AND inputs_at IS NOT NULL AND have_at >= inputs_at THEN
  RETURN;
END IF;

-- Newest change delivered (Plex wall-clock nanoseconds); CAST via STRING so a raw table
-- recreated with a TIMESTAMP column cannot stop the refresh. The live_* tables exist only in
-- PlexProd ({live}).
EXECUTE IMMEDIATE REPLACE(REPLACE("""
  MERGE `${project}.PlexOps.data_freshness_facts` T
  USING (
    WITH odbc AS (
      SELECT 'label_design' AS report_group, 'raw_Sales_v_PO' AS raw_table,
             (SELECT MAX(SAFE_CAST(CAST(t.Update_Date AS STRING) AS INT64)) FROM `${project}.{ds}.raw_Sales_v_PO` t) AS ns
      UNION ALL SELECT 'revenue', 'raw_Sales_v_Shipper', GREATEST(
             IFNULL((SELECT MAX(SAFE_CAST(CAST(t.Add_Date AS STRING) AS INT64)) FROM `${project}.{ds}.raw_Sales_v_Shipper` t), 0),
             IFNULL((SELECT MAX(SAFE_CAST(CAST(t.Updated_Date AS STRING) AS INT64)) FROM `${project}.{ds}.raw_Accounting_v_AR_Invoice` t), 0))
      UNION ALL SELECT 'production', 'raw_Part_v_Production',
             (SELECT MAX(SAFE_CAST(CAST(t.Record_Date AS STRING) AS INT64)) FROM `${project}.{ds}.raw_Part_v_Production` t)
    ),
    loaded AS (
      SELECT table_id, TIMESTAMP_MILLIS(last_modified_time) AS loaded_at FROM `${project}.{ds}.__TABLES__`
    ),
    live AS ({live})
    SELECT '{ds}' AS dataset, o.report_group, o.raw_table, o.ns AS odbc_ns,
           ld.loaded_at AS odbc_loaded_at, lv.read_at AS screens_read_at
    FROM odbc o
    LEFT JOIN loaded ld ON ld.table_id = o.raw_table
    LEFT JOIN live lv ON lv.report_group = o.report_group
  ) S
  ON T.dataset = S.dataset AND T.report_group = S.report_group
  WHEN MATCHED THEN UPDATE SET raw_table = S.raw_table, odbc_ns = S.odbc_ns,
       odbc_loaded_at = S.odbc_loaded_at, screens_read_at = S.screens_read_at,
       inputs_modified_at = @inputs_at, refreshed_at = CURRENT_TIMESTAMP()
  WHEN NOT MATCHED THEN INSERT (dataset, report_group, raw_table, odbc_ns, odbc_loaded_at,
       screens_read_at, inputs_modified_at, refreshed_at)
       VALUES (S.dataset, S.report_group, S.raw_table, S.odbc_ns, S.odbc_loaded_at,
       S.screens_read_at, @inputs_at, CURRENT_TIMESTAMP())""",
  '{live}', IF(ds = 'PlexProd', """
      SELECT 'label_design' AS report_group,
             (SELECT MAX(l.loaded_at) FROM `${project}.PlexProd.live_order_releases` l) AS read_at
      UNION ALL SELECT 'revenue', LEAST(
             (SELECT MAX(l.loaded_at) FROM `${project}.PlexProd.live_shipper_history` l),
             (SELECT MAX(l.loaded_at) FROM `${project}.PlexProd.live_shipping_revenue` l))
      UNION ALL SELECT 'production',
             (SELECT MAX(l.loaded_at) FROM `${project}.PlexProd.live_production` l)""",
      "SELECT CAST(NULL AS STRING) AS report_group, CAST(NULL AS TIMESTAMP) AS read_at")),
  '{ds}', ds)
USING inputs_at AS inputs_at;
