-- A&O ingest tables (v2, 2026-12-16). deploy.sh runs this (IF NOT EXISTS / OR REPLACE): safe to rerun.
-- Shape from Gerard Lucas (Conperio, 12-16): A&O sends a work center's CURRENT state on a status or job change
-- and on a timer, plus counts / OEE per hour, shift, day and setup. No start/end of past statuses: the view
-- ao_status_periods rebuilds them from consecutive messages.

CREATE TABLE IF NOT EXISTS `voxdatalake.PlexOps.ao_messages` (
  message_id       STRING    NOT NULL OPTIONS(description="Sender's id, or h-<hash> of the content; the streaming insertId"),
  event_time       TIMESTAMP NOT NULL OPTIONS(description="When A&O read the state at the machine"),
  time_source      STRING    OPTIONS(description="sender | received (settings: time.missing_event_time)"),
  trigger          STRING    OPTIONS(description="status_change | job_change | periodic | unspecified, as sent"),
  workcenter       STRING    NOT NULL OPTIONS(description="Plex work center name (after settings.workcenters.map)"),
  workcenter_raw   STRING    OPTIONS(description="The name A&O sent"),
  status           STRING    OPTIONS(description="running | idle | down | setup | off | planned_stop | unknown"),
  status_raw       STRING    OPTIONS(description="A&O's own word"),
  reason           STRING,
  job_no           STRING,
  part_no          STRING,
  sender           STRING,
  payload          STRING    OPTIONS(description="The message exactly as sent (JSON)"),
  settings_version INT64     OPTIONS(description="ao_ingest_settings version that read it"),
  received_at      TIMESTAMP NOT NULL
)
PARTITION BY DATE(event_time)
CLUSTER BY workcenter
OPTIONS(description="A&O (Conperio) machine state messages. docs/AO_INGEST.md");

CREATE TABLE IF NOT EXISTS `voxdatalake.PlexOps.ao_metrics` (
  metric_id      STRING    NOT NULL OPTIONS(description="message_id:scope:period; the streaming insertId"),
  message_id     STRING    NOT NULL,
  event_time     TIMESTAMP NOT NULL,
  workcenter     STRING    NOT NULL,
  job_no         STRING,
  part_no        STRING,
  scope          STRING    NOT NULL OPTIONS(description="hour | shift | day | setup"),
  period_start   TIMESTAMP OPTIONS(description="NULL for setup (the loaded job)"),
  period_end     TIMESTAMP,
  shift          STRING,
  good_qty       FLOAT64,
  scrap_qty      FLOAT64,
  total_qty      FLOAT64,
  availability   FLOAT64   OPTIONS(description="Fraction: 0.85 = 85%"),
  performance    FLOAT64,
  quality        FLOAT64,
  oee            FLOAT64,
  received_at    TIMESTAMP NOT NULL
)
PARTITION BY DATE(event_time)
CLUSTER BY workcenter, scope
OPTIONS(description="A&O counts and OEE per hour / shift / day / setup, as of each message. Read ao_metrics_latest.");

CREATE TABLE IF NOT EXISTS `voxdatalake.PlexOps.ao_ingest_calls` (
  received_at      TIMESTAMP NOT NULL,
  status_code      INT64     NOT NULL,
  dry_run          BOOL,
  messages         INT64,
  metrics          INT64,
  errors           STRING    OPTIONS(description="JSON list of what was refused and why"),
  client_ip        STRING,
  user_agent       STRING,
  settings_version INT64,
  body_excerpt     STRING    OPTIONS(description="First 4,000 characters of refused or partly refused bodies")
)
PARTITION BY DATE(received_at)
OPTIONS(description="Every call to ao-ingest, refused ones included", partition_expiration_days=180);

CREATE TABLE IF NOT EXISTS `voxdatalake.PlexOps.ao_ingest_settings` (
  version   INT64     NOT NULL,
  saved_at  TIMESTAMP NOT NULL,
  saved_by  STRING,
  note      STRING,
  settings  STRING    NOT NULL OPTIONS(description="Full settings JSON (deploy/ao_ingest/settings.py)")
)
OPTIONS(description="ao-ingest settings, one row per saved version; the newest applies. Edit on /admin.");

-- Newest copy of each message (a resend after the streaming dedupe window replaces, never doubles).
CREATE OR REPLACE VIEW `voxdatalake.PlexOps.ao_messages_dedup` AS
SELECT * EXCEPT(rn) FROM (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY message_id ORDER BY received_at DESC) rn
  FROM `voxdatalake.PlexOps.ao_messages`)
WHERE rn = 1;

-- Status periods rebuilt from the messages: a period starts at a message whose status differs from the one
-- before it (per work center) and ends at the next such change. The open period has end_time NULL.
-- A gap in messages (A&O or the internet down) stretches the period before it: compare with ao_ingest_calls.
CREATE OR REPLACE VIEW `voxdatalake.PlexOps.ao_status_periods` AS
WITH m AS (
  SELECT workcenter, event_time, status, reason, job_no, part_no,
         LAG(status) OVER w AS prev_status,
         LAG(job_no) OVER w AS prev_job
  FROM `voxdatalake.PlexOps.ao_messages_dedup`
  WHERE status IS NOT NULL
  WINDOW w AS (PARTITION BY workcenter ORDER BY event_time)
),
starts AS (
  SELECT * FROM m
  WHERE prev_status IS NULL OR status != prev_status OR IFNULL(job_no, '') != IFNULL(prev_job, '')
)
SELECT workcenter, status, reason, job_no, part_no,
       event_time AS start_time,
       LEAD(event_time) OVER (PARTITION BY workcenter ORDER BY event_time) AS end_time,
       TIMESTAMP_DIFF(LEAD(event_time) OVER (PARTITION BY workcenter ORDER BY event_time), event_time, SECOND) AS seconds
FROM starts;

-- The latest figures per work center and period: counts and OEE are running totals, so the newest message wins.
CREATE OR REPLACE VIEW `voxdatalake.PlexOps.ao_metrics_latest` AS
SELECT * EXCEPT(rn) FROM (
  SELECT *, ROW_NUMBER() OVER (
    PARTITION BY workcenter, scope, IFNULL(CAST(period_start AS STRING), ''), IF(scope = 'setup', IFNULL(job_no, ''), '')
    ORDER BY event_time DESC, received_at DESC) rn
  FROM `voxdatalake.PlexOps.ao_metrics`)
WHERE rn = 1;
