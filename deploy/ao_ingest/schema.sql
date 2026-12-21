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
  reason           STRING    OPTIONS(description="Our reason text (settings.reasons.map), else as sent"),
  reason_code      STRING    OPTIONS(description="The reason code or word A&O sent"),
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
  count_mode     STRING    OPTIONS(description="running_total | delta: how the counts were sent (settings)"),
  oee_source     STRING    OPTIONS(description="sender | computed (availability x performance x quality)"),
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

-- 12-21 columns, for tables made before them (no-ops otherwise).
ALTER TABLE `voxdatalake.PlexOps.ao_messages` ADD COLUMN IF NOT EXISTS reason_code STRING;
ALTER TABLE `voxdatalake.PlexOps.ao_metrics` ADD COLUMN IF NOT EXISTS count_mode STRING;
ALTER TABLE `voxdatalake.PlexOps.ao_metrics` ADD COLUMN IF NOT EXISTS oee_source STRING;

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
  SELECT workcenter, event_time, status, reason, reason_code, job_no, part_no,
         LAG(status) OVER w AS prev_status,
         LAG(job_no) OVER w AS prev_job,
         -- the last reason sent before this message: periodic messages without a reason do not split a period
         LAST_VALUE(reason IGNORE NULLS) OVER (w ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prev_reason
  FROM `voxdatalake.PlexOps.ao_messages_dedup`
  WHERE status IS NOT NULL
  WINDOW w AS (PARTITION BY workcenter ORDER BY event_time)
),
starts AS (
  SELECT * FROM m
  WHERE prev_status IS NULL OR status != prev_status OR IFNULL(job_no, '') != IFNULL(prev_job, '')
     OR (reason IS NOT NULL AND reason != IFNULL(prev_reason, ''))
)
SELECT workcenter, status, reason, reason_code, job_no, part_no,
       event_time AS start_time,
       LEAD(event_time) OVER (PARTITION BY workcenter ORDER BY event_time) AS end_time,
       TIMESTAMP_DIFF(LEAD(event_time) OVER (PARTITION BY workcenter ORDER BY event_time), event_time, SECOND) AS seconds
FROM starts;

-- The figures per work center and period, for either way of sending counts (settings.metrics.count_mode,
-- kept on each row): running_total -> the newest value; delta -> the sum of the changes. If the mode changed
-- inside a period: the newest running total plus the deltas after it. OEE parts: the newest value sent.
-- Rows are deduped by metric_id first, so a resend never adds a delta twice.
CREATE OR REPLACE VIEW `voxdatalake.PlexOps.ao_metrics_latest` AS
WITH d AS (
  SELECT * EXCEPT(rn) FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY metric_id ORDER BY received_at DESC) rn
    FROM `voxdatalake.PlexOps.ao_metrics`)
  WHERE rn = 1
),
k AS (
  SELECT *,
    IFNULL(CAST(period_start AS STRING), '') AS pkey,
    IF(scope = 'setup', IFNULL(job_no, ''), '') AS jkey,
    IFNULL(count_mode, 'running_total') = 'delta' AS is_delta
  FROM d
),
t AS (
  SELECT *, MAX(IF(NOT is_delta AND COALESCE(good_qty, scrap_qty, total_qty) IS NOT NULL, event_time, NULL))
              OVER (PARTITION BY workcenter, scope, pkey, jkey) AS last_total_at
  FROM k
),
agg AS (
SELECT
  workcenter, scope,
  ANY_VALUE(period_start) AS period_start,
  ARRAY_AGG(period_end IGNORE NULLS ORDER BY event_time DESC LIMIT 1)[SAFE_OFFSET(0)] AS period_end,
  ARRAY_AGG(shift IGNORE NULLS ORDER BY event_time DESC LIMIT 1)[SAFE_OFFSET(0)] AS shift,
  ARRAY_AGG(job_no IGNORE NULLS ORDER BY event_time DESC LIMIT 1)[SAFE_OFFSET(0)] AS job_no,
  ARRAY_AGG(part_no IGNORE NULLS ORDER BY event_time DESC LIMIT 1)[SAFE_OFFSET(0)] AS part_no,
  ARRAY_AGG(IF(NOT is_delta AND event_time = last_total_at, STRUCT(good_qty, scrap_qty, total_qty), NULL)
            IGNORE NULLS ORDER BY received_at DESC LIMIT 1)[SAFE_OFFSET(0)] AS t,
  SUM(IF(is_delta AND (last_total_at IS NULL OR event_time > last_total_at), good_qty, NULL)) AS d_good,
  SUM(IF(is_delta AND (last_total_at IS NULL OR event_time > last_total_at), scrap_qty, NULL)) AS d_scrap,
  SUM(IF(is_delta AND (last_total_at IS NULL OR event_time > last_total_at), total_qty, NULL)) AS d_total,
  ARRAY_AGG(availability IGNORE NULLS ORDER BY event_time DESC, received_at DESC LIMIT 1)[SAFE_OFFSET(0)] AS availability,
  ARRAY_AGG(performance IGNORE NULLS ORDER BY event_time DESC, received_at DESC LIMIT 1)[SAFE_OFFSET(0)] AS performance,
  ARRAY_AGG(quality IGNORE NULLS ORDER BY event_time DESC, received_at DESC LIMIT 1)[SAFE_OFFSET(0)] AS quality,
  ARRAY_AGG(IF(oee IS NULL, NULL, STRUCT(oee, oee_source)) IGNORE NULLS ORDER BY event_time DESC, received_at DESC LIMIT 1)[SAFE_OFFSET(0)] AS o,
  ARRAY_AGG(count_mode IGNORE NULLS ORDER BY event_time DESC LIMIT 1)[SAFE_OFFSET(0)] AS count_mode,
  MAX(event_time) AS last_event_time,
  COUNT(DISTINCT message_id) AS messages
FROM t
GROUP BY workcenter, scope, pkey, jkey
)
SELECT workcenter, scope, period_start, period_end, shift, job_no, part_no,
  IF(t.good_qty IS NULL AND d_good IS NULL, NULL, IFNULL(t.good_qty, 0) + IFNULL(d_good, 0)) AS good_qty,
  IF(t.scrap_qty IS NULL AND d_scrap IS NULL, NULL, IFNULL(t.scrap_qty, 0) + IFNULL(d_scrap, 0)) AS scrap_qty,
  IF(t.total_qty IS NULL AND d_total IS NULL, NULL, IFNULL(t.total_qty, 0) + IFNULL(d_total, 0)) AS total_qty,
  availability, performance, quality, o.oee AS oee, o.oee_source AS oee_source,
  count_mode, last_event_time, messages
FROM agg;
