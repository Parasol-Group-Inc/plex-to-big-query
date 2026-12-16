-- Weekly FULL copy of every hand-built BigQuery table into the DR project (since 2026-12-03).
-- Runs as a scheduled query INSIDE the DR project (scripts/dr/setup_dr.sh puts it there), as the
-- DR project's own service account, which can only READ voxdatalake. So a mistake, a compromised
-- key or a deleted voxdatalake project cannot touch these copies, and nothing here can change a
-- voxdatalake table (Jennilyn's datasets included).
--
-- Same tables as terraform/backup_snapshots.sql (keep the dataset list and the skip rules in
-- step; tests/test_dr_backup.py checks it), plus Backups.object_definitions (every view's SQL).
-- Unlike those snapshots, these are COPIES: independent of the source tables.
-- Lands in <DR>.dr_backup.<Dataset>__<table>_<YYYYMMDD>; that dataset expires tables after 120 days.
-- The run log is <DR>.dr_meta.dr_copy_runs (no expiry).
-- {DR} is replaced with the DR project id by setup_dr.sh.
DECLARE datasets ARRAY<STRING> DEFAULT [
  'PlexOps', 'PlexProd', 'PlexTest', 'VoxScorecardsLive', 'plex_fg_prices', 'plex_mirror',
  'sandbox', 'QuickBooksSandbox'
];
DECLARE src_tables ARRAY<STRING>;
DECLARE failed ARRAY<STRING> DEFAULT [];

CREATE TABLE IF NOT EXISTS `{DR}.dr_meta.dr_copy_runs` (
  run_at TIMESTAMP, tables INT64, failed INT64, detail STRING
) OPTIONS (description = 'One row per weekly DR copy; the voxdatalake watchdog reads it.');

SET src_tables = ARRAY_CONCAT((
  SELECT ARRAY_AGG(CONCAT(table_schema, '.', table_name) ORDER BY table_schema, table_name)
  FROM `voxdatalake.region-us.INFORMATION_SCHEMA.TABLES`
  WHERE table_schema IN UNNEST(datasets)
    AND table_type = 'BASE TABLE'
    AND NOT STARTS_WITH(table_name, 'raw_')
    AND NOT STARTS_WITH(table_name, 'live_')
    AND table_name NOT IN ('data_freshness_facts')
), ['Backups.object_definitions']);

FOR t IN (SELECT x FROM UNNEST(src_tables) AS x) DO
  BEGIN
    EXECUTE IMMEDIATE FORMAT("""
      CREATE TABLE IF NOT EXISTS `{DR}.dr_backup.%s_%s` COPY `voxdatalake.%s`""",
      REPLACE(t.x, '.', '__'), FORMAT_DATE('%Y%m%d', CURRENT_DATE()), t.x);
  EXCEPTION WHEN ERROR THEN
    SET failed = ARRAY_CONCAT(failed, [CONCAT(t.x, ': ', @@error.message)]);
  END;
END FOR;

INSERT INTO `{DR}.dr_meta.dr_copy_runs` (run_at, tables, failed, detail)
VALUES (CURRENT_TIMESTAMP(), ARRAY_LENGTH(src_tables), ARRAY_LENGTH(failed),
        SUBSTR(ARRAY_TO_STRING(failed, ' | '), 1, 5000));

IF ARRAY_LENGTH(failed) > 0 THEN
  RAISE USING MESSAGE = FORMAT('dr_copy_weekly: %d of %d table(s) not copied: %s',
    ARRAY_LENGTH(failed), ARRAY_LENGTH(src_tables), ARRAY_TO_STRING(failed, ' | '));
END IF;
