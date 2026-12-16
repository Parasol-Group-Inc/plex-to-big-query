-- Weekly snapshots of the tables that exist only in BigQuery (no Plex source, no copy in git).
-- Run by the `backup_snapshots_weekly` scheduled query (terraform/main.tf).
-- Snapshots land in voxdatalake.Backups as <Dataset>__<table>_<YYYYMMDD> and expire after 90 days.
--
-- Since 2026-12-03 the tables are FOUND, not listed: every ordinary table (BASE TABLE) in the
-- datasets below, except what is rebuilt by itself (raw_* from Plex, live_* from the screens
-- job, data_freshness_facts from the raw tables). A new table is backed up the next Monday
-- without a code change. Before that a hand-kept list of 33 tables missed pick_events, the
-- email/watchdog logs, plex_fg_prices, plex_mirror and five of Jennilyn's VoxScorecardsLive tables.
-- Read-only on the sources: a snapshot never changes the table it copies. External (Sheets)
-- tables and views are not BASE TABLEs, so they are never touched.
--
-- `required` must exist: a renamed or deleted required table fails the run, naming it (the
-- watchdog also checks each one is in the newest set). It holds the tables whose loss would
-- hurt most: the old hand-kept list plus the picking tracker's record.
--
-- A table that fails is skipped, the rest are still backed up, and the run then fails naming
-- every skipped table (2026-12-01: one renamed Monday table used to stop the whole loop).
DECLARE datasets ARRAY<STRING> DEFAULT [
  'PlexOps', 'PlexProd', 'PlexTest', 'VoxScorecardsLive', 'plex_fg_prices', 'plex_mirror',
  'sandbox', 'QuickBooksSandbox'
];
DECLARE required ARRAY<STRING> DEFAULT [
  'PlexProd.label_design_push_log', 'PlexProd.safety_incidents', 'PlexProd.scorecard_goals',
  'PlexProd.scorecard_goals_app', 'PlexProd.msl_item_inputs', 'PlexProd.msl_rules',
  'PlexProd.turnaround_standards', 'PlexProd.job_run_log', 'PlexProd.msl_demand_daily',
  'PlexOps.etl_schedule', 'PlexOps.etl_dispatch_log', 'PlexOps.pick_events',
  'PlexTest.plex_api_audit', 'PlexTest.plex_api_payloads', 'PlexTest.plex_api_push_log',
  'VoxScorecardsLive.DN_15_MO_Expiring', 'VoxScorecardsLive.Overstock_NS', 'VoxScorecardsLive.Product_Cost',
  'VoxScorecardsLive.SalesDB_YTD', 'VoxScorecardsLive.SalesQuotesLanding', 'VoxScorecardsLive.daily_sales_activity',
  'VoxScorecardsLive.high_risk_snapshots', 'VoxScorecardsLive.new_activities_18405028203',
  'VoxScorecardsLive.new_forecast_18415088271', 'VoxScorecardsLive.new_opportunities_18405027980',
  'VoxScorecardsLive.pipeline_snapshot', 'VoxScorecardsLive.sales_goals', 'VoxScorecardsLive.shipping_daily_ops',
  'VoxScorecardsLive.shipping_revenue_blanket_daily', 'VoxScorecardsLive.shipping_revenue_daily',
  'VoxScorecardsLive.shipping_revenue_shipped_daily', 'VoxScorecardsLive.stalled_won_lost_18409621334',
  'PlexProd.part_usage_monthly',
  'PlexProd.manual_data_access'
];
DECLARE src_tables ARRAY<STRING>;
DECLARE failed ARRAY<STRING> DEFAULT [];

SET src_tables = (
  SELECT ARRAY_AGG(CONCAT(table_schema, '.', table_name) ORDER BY table_schema, table_name)
  FROM `voxdatalake.region-us.INFORMATION_SCHEMA.TABLES`
  WHERE table_schema IN UNNEST(datasets)
    AND table_type = 'BASE TABLE'
    AND NOT STARTS_WITH(table_name, 'raw_')
    AND NOT STARTS_WITH(table_name, 'live_')
    AND table_name NOT IN ('data_freshness_facts')
);

-- A required table that no longer exists: report it (the loop below cannot see it).
SET failed = ARRAY(
  SELECT CONCAT(r, ': required table not found (renamed or deleted?)')
  FROM UNNEST(required) AS r
  WHERE r NOT IN UNNEST(src_tables)
);

FOR t IN (SELECT x FROM UNNEST(src_tables) AS x) DO
  BEGIN
    EXECUTE IMMEDIATE FORMAT("""
      CREATE SNAPSHOT TABLE IF NOT EXISTS `voxdatalake.Backups.%s_%s`
      CLONE `voxdatalake.%s`
      OPTIONS (expiration_timestamp = TIMESTAMP_ADD(CURRENT_TIMESTAMP(), INTERVAL 90 DAY))""",
      REPLACE(t.x, '.', '__'), FORMAT_DATE('%Y%m%d', CURRENT_DATE()), t.x);
  EXCEPTION WHEN ERROR THEN
    SET failed = ARRAY_CONCAT(failed, [CONCAT(t.x, ': ', @@error.message)]);
  END;
END FOR;

IF ARRAY_LENGTH(failed) > 0 THEN
  RAISE USING MESSAGE = FORMAT('backup_snapshots: %d of %d table(s) not backed up: %s',
    ARRAY_LENGTH(failed), ARRAY_LENGTH(src_tables), ARRAY_TO_STRING(failed, ' | '));
END IF;
