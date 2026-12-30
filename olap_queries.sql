-- OLAP layer: slice, dice, drill-down, roll-up, cube
-- Dimensions: department, month/year, diagnosis, city, room, insurance
-- Measures: patients, total bill, average stay, average bill per day

-- SLICE: only December 2026, by department
SELECT d.department_name, COUNT(*) AS patients, SUM(f.bill_amount) AS total_bill
FROM fact_admissions f
JOIN dim_date dt ON f.date_id = dt.date_id
JOIN dim_department d ON f.department_id = d.department_id
WHERE dt.year = 2026 AND dt.month = 12
GROUP BY d.department_name
ORDER BY total_bill DESC;

-- DICE: December 2026 + Cardiology + Delhi
SELECT COUNT(*) AS patients, SUM(f.bill_amount) AS total_bill, AVG(f.stay_days) AS avg_stay
FROM fact_admissions f
JOIN dim_date dt ON f.date_id = dt.date_id
JOIN dim_department d ON f.department_id = d.department_id
JOIN dim_patient p ON f.patient_key = p.patient_key
WHERE dt.year = 2026 AND dt.month = 12
  AND d.department_name = 'Cardiology' AND p.city = 'New Delhi';

-- DRILL-DOWN: year -> month -> day
SELECT dt.year, COUNT(*) AS patients, SUM(f.bill_amount) AS total_bill
FROM fact_admissions f JOIN dim_date dt ON f.date_id = dt.date_id
GROUP BY dt.year ORDER BY dt.year;

SELECT dt.year, dt.month, COUNT(*) AS patients, SUM(f.bill_amount) AS total_bill
FROM fact_admissions f JOIN dim_date dt ON f.date_id = dt.date_id
GROUP BY dt.year, dt.month ORDER BY dt.year, dt.month;

-- ROLL-UP with subtotals
SELECT d.department_name, dt.year, COUNT(*) AS patients, SUM(f.bill_amount) AS total_bill
FROM fact_admissions f
JOIN dim_date dt ON f.date_id = dt.date_id
JOIN dim_department d ON f.department_id = d.department_id
GROUP BY ROLLUP (d.department_name, dt.year)
ORDER BY d.department_name, dt.year;

-- CUBE: every combination of department and month, plus grand total
SELECT d.department_name, dt.month, COUNT(*) AS patients, SUM(f.bill_amount) AS total_bill
FROM fact_admissions f
JOIN dim_date dt ON f.date_id = dt.date_id
JOIN dim_department d ON f.department_id = d.department_id
GROUP BY CUBE (d.department_name, dt.month)
ORDER BY d.department_name, dt.month;

-- Materialized cube for the dashboard (pre-joined answers, fast reads)
DROP MATERIALIZED VIEW IF EXISTS cube_department_month;
CREATE MATERIALIZED VIEW cube_department_month AS
SELECT d.department_name, dt.year, dt.month,
       COUNT(*) AS patients,
       SUM(f.bill_amount) AS total_bill,
       AVG(f.stay_days) AS avg_stay,
       AVG(f.bill_per_day) AS avg_bill_per_day
FROM fact_admissions f
JOIN dim_date dt ON f.date_id = dt.date_id
JOIN dim_department d ON f.department_id = d.department_id
GROUP BY d.department_name, dt.year, dt.month;

-- Dashboard chart queries
SELECT dt.year, dt.month, COUNT(*) AS admissions
FROM fact_admissions f JOIN dim_date dt ON f.date_id = dt.date_id
GROUP BY dt.year, dt.month ORDER BY dt.year, dt.month;

SELECT d.department_name, SUM(f.bill_amount) AS total_bill
FROM fact_admissions f JOIN dim_department d ON f.department_id = d.department_id
GROUP BY d.department_name ORDER BY total_bill DESC;

SELECT dg.disease, COUNT(*) AS patients
FROM fact_admissions f JOIN dim_diagnosis dg ON f.diagnosis_id = dg.diagnosis_id
GROUP BY dg.disease ORDER BY patients DESC LIMIT 10;

SELECT p.city, COUNT(*) AS patients, SUM(f.bill_amount) AS total_bill
FROM fact_admissions f JOIN dim_patient p ON f.patient_key = p.patient_key
GROUP BY p.city ORDER BY patients DESC;
