-- panel_admissions.sql
-- Fetch race and admission_type for the 879-row strict five-index panel.
COPY (
  SELECT a.hadm_id, a.race, a.admission_type
  FROM mimiciv_hosp.admissions a
  JOIN read_csv_auto('outputs/interim/cbc_export_v2.csv', header = true) p USING (hadm_id)
  ORDER BY a.hadm_id
) TO 'outputs/interim/panel_admissions.csv' (FORMAT CSV, HEADER true);
