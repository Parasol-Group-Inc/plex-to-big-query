-- PlexOps.ao_machine_events: what Conperio's A&O server sends to deploy/ao_ingest (draft 2026-12-14).
-- One row per event, append-only. deploy.sh creates the table and the view (IF NOT EXISTS / OR REPLACE).
CREATE TABLE IF NOT EXISTS `voxdatalake.PlexOps.ao_machine_events` (
  event_id            STRING    NOT NULL OPTIONS(description="Sender's id; also the streaming insertId"),
  event_type          STRING    NOT NULL OPTIONS(description="status | count | oee"),
  workcenter          STRING    NOT NULL OPTIONS(description="Plex work center name as A&O knows it"),
  workcenter_key      INT64     OPTIONS(description="Plex Workcenter_Key, when A&O has it"),
  start_time          TIMESTAMP NOT NULL,
  end_time            TIMESTAMP OPTIONS(description="NULL while a status is still open"),
  status              STRING    OPTIONS(description="running | idle | down | setup | off | planned_stop | unknown"),
  reason              STRING    OPTIONS(description="Downtime / stop reason as A&O records it"),
  job_no              STRING,
  part_no             STRING,
  good_qty            FLOAT64,
  scrap_qty           FLOAT64,
  ideal_rate_per_hour FLOAT64,
  availability        FLOAT64,
  performance         FLOAT64,
  quality             FLOAT64,
  oee                 FLOAT64,
  payload             STRING    OPTIONS(description="The event exactly as sent (JSON)"),
  sender              STRING,
  received_at         TIMESTAMP NOT NULL
)
PARTITION BY DATE(start_time)
CLUSTER BY workcenter, event_type
OPTIONS(description="A&O (Conperio) machine events pushed to the ao-ingest endpoint. docs/AO_INGEST.md");

-- Newest row per event_id: a resend after the streaming dedupe window replaces, never doubles.
CREATE OR REPLACE VIEW `voxdatalake.PlexOps.ao_machine_events_dedup` AS
SELECT * EXCEPT(rn) FROM (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY received_at DESC) rn
  FROM `voxdatalake.PlexOps.ao_machine_events`)
WHERE rn = 1;
