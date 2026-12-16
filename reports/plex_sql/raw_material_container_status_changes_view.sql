-- raw_material_container_status_changes_report — Plex SQL Developer equivalent
-- plex_equivalent_of: reports/sql/raw_material_container_status_changes_view.sql
-- confidence: medium
-- plex_views: Part_v_Container_Change2, Part_v_Part, Part_v_Lot, Plexus_Control_v_Plexus_User
-- notes: Same rows as the BigQuery view: each Raw Materials container's first change row since 2026-10-14
-- plus every row whose status differs from the container's previous row. LAG works in SQL Developer
-- (T-SQL); it does NOT work over ODBC (syntax error, 2026-12-02), which is why the ETL computes it in
-- BigQuery. Not yet run in Plex SQL Developer.

WITH chg AS (
  SELECT
    c.Change_Key, c.Serial_No, c.Part_Key, c.Lot_Key, c.Change_Date,
    c.Container_Status AS New_Status, c.Last_Action, c.Location, c.Quantity, c.Change_By,
    LAG(c.Container_Status) OVER (PARTITION BY c.Serial_No ORDER BY c.Change_Date, c.Change_Key) AS Old_Status,
    ROW_NUMBER()            OVER (PARTITION BY c.Serial_No ORDER BY c.Change_Date, c.Change_Key) AS Seq
  FROM Part_v_Container_Change2 AS c
  JOIN Part_v_Part AS p ON p.Part_Key = c.Part_Key
  WHERE c.Change_Date >= '2026-10-14'
    AND p.Part_Type = 'Raw Materials'
)
SELECT
  chg.Serial_No, chg.Part_Key, p.Part_No, p.Name AS Part_Name, chg.Lot_Key, l.Lot_No,
  chg.Change_Date, chg.Old_Status, chg.New_Status,
  CASE WHEN chg.Seq = 1 THEN 1 ELSE 0 END AS Is_First_Record,
  chg.Last_Action, chg.Location, chg.Quantity, chg.Change_By,
  LTRIM(RTRIM(ISNULL(u.First_Name, '') + ' ' + ISNULL(u.Last_Name, ''))) AS Change_By_Name,
  chg.Change_Key
FROM chg
JOIN Part_v_Part AS p ON p.Part_Key = chg.Part_Key
LEFT JOIN Part_v_Lot AS l ON l.Lot_Key = chg.Lot_Key
LEFT JOIN Plexus_Control_v_Plexus_User AS u ON u.Plexus_User_No = chg.Change_By
WHERE chg.Seq = 1 OR ISNULL(chg.Old_Status, '') <> ISNULL(chg.New_Status, '')
ORDER BY chg.Serial_No, chg.Change_Date, chg.Change_Key
