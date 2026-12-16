-- Daily copy of every object DEFINITION in the project (since 2026-12-03): views, materialized
-- views, tables (their schema), table functions and procedures, in every dataset but Backups.
-- Run by the `backup_definitions_daily` scheduled query (terraform/main.tf).
--
-- Why: Jennilyn builds views in the console (VoxScorecardsLive: 65 views on 11-19), and the only
-- copy of their SQL was scripts/backup_custom_views.py, run by hand from a laptop. The weekly
-- snapshots (backup_snapshots.sql) copy table DATA, not view SQL. This keeps both in the cloud.
--
-- Read-only on every dataset: it reads INFORMATION_SCHEMA (metadata) and writes only to Backups.
-- A row is added only when an object is new or its DDL changed, so the table is a history:
-- "what did this view say on 11-26?" is one query. An object that disappears gets a 'DROPPED'
-- row. Restore a view: run its newest `ddl` (a full CREATE statement) in the console.
--
--   SELECT captured_at, kind, ddl FROM `voxdatalake.Backups.object_definitions`
--   WHERE dataset = 'VoxScorecardsLive' AND name = 'vw_oos_report' ORDER BY captured_at DESC
DECLARE changed INT64;

CREATE TABLE IF NOT EXISTS `voxdatalake.Backups.object_definitions` (
  captured_at TIMESTAMP, dataset STRING, name STRING, kind STRING, ddl STRING, ddl_hash STRING
) OPTIONS (description = 'History of every view / table / routine definition (terraform/backup_definitions.sql). No expiry.');

CREATE TABLE IF NOT EXISTS `voxdatalake.Backups.object_definitions_runs` (
  checked_at TIMESTAMP, objects INT64, changed INT64
) OPTIONS (description = 'One row per daily run of backup_definitions.sql; the watchdog checks it.');

CREATE TEMP TABLE cur AS
SELECT table_schema AS dataset, table_name AS name, table_type AS kind, ddl
FROM `voxdatalake.region-us.INFORMATION_SCHEMA.TABLES`
WHERE table_schema != 'Backups' AND table_type != 'SNAPSHOT'
UNION ALL
SELECT routine_schema, routine_name, routine_type, ddl
FROM `voxdatalake.region-us.INFORMATION_SCHEMA.ROUTINES`
WHERE routine_schema != 'Backups';

CREATE TEMP TABLE prev AS
SELECT dataset, name, ddl_hash
FROM `voxdatalake.Backups.object_definitions`
WHERE TRUE
QUALIFY ROW_NUMBER() OVER (PARTITION BY dataset, name ORDER BY captured_at DESC) = 1;

INSERT INTO `voxdatalake.Backups.object_definitions` (captured_at, dataset, name, kind, ddl, ddl_hash)
SELECT CURRENT_TIMESTAMP(), c.dataset, c.name, c.kind, c.ddl, TO_HEX(SHA256(IFNULL(c.ddl, '')))
FROM cur AS c LEFT JOIN prev AS p USING (dataset, name)
WHERE p.ddl_hash IS NULL OR p.ddl_hash != TO_HEX(SHA256(IFNULL(c.ddl, '')))
UNION ALL
SELECT CURRENT_TIMESTAMP(), p.dataset, p.name, 'DROPPED', CAST(NULL AS STRING), 'dropped'
FROM prev AS p LEFT JOIN cur AS c USING (dataset, name)
WHERE c.name IS NULL AND p.ddl_hash != 'dropped';
SET changed = @@row_count;

INSERT INTO `voxdatalake.Backups.object_definitions_runs` (checked_at, objects, changed)
SELECT CURRENT_TIMESTAMP(), (SELECT COUNT(*) FROM cur), changed;
