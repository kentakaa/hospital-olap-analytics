# CityCare Hospital — OLAP Cube Analytics

A hospital data warehouse with an OLAP cube and an interactive analytics
dashboard. Raw patient records go through ETL into a PostgreSQL star schema,
a Flask API answers OLAP questions (slice, dice, roll-up, drill-down), and a
single-page dashboard renders the cube in five representations: 3D towers,
heatmap, line chart, bar chart and donut chart.

**Created by Arshad**

![Dashboard](docs/dashboard.png)

## Pipeline

```text
hospital_data_final.csv   (883 cleaned patient records, 23 columns)
        |
        |  ETL (etl.py, pandas + psycopg2)
        v
PostgreSQL warehouse `hospital_dw`
  star schema: fact_admissions + 7 dimension tables
  materialized view: cube_department_month
        |
        |  SQL aggregation (GROUP BY / ROLLUP / CUBE)
        v
Flask API (app.py, localhost:5000)
        |
        |  JSON
        v
Dashboard (hospital-olap-dashboard.html)
  Three.js cube · Chart.js · heatmap · insights
```

## Data Warehouse Design

**Fact table** — `fact_admissions`: one row per admission, holding dimension
keys and measures (`bill_amount`, `bill_per_day`, `stay_days`, `age`,
`is_discharged`).

**Dimension tables** — the ways the cube can be sliced:

| Dimension | Table | Example values |
|---|---|---|
| Date | `dim_date` | day, month, quarter, year |
| Patient | `dim_patient` | age group, gender, blood group, city |
| Department | `dim_department` | Cardiology, Neurology, … (12) |
| Doctor | `dim_doctor` | 12 consulting doctors |
| Diagnosis | `dim_diagnosis` | 47 diagnoses |
| Room | `dim_room` | General Ward, ICU, Private, Semi-Private |
| Insurance | `dim_insurance` | Insured, Self-pay, Government Scheme, Pending Verification |

**Dataset:** 883 patients, 10 cities, admissions from Jan 2025 to Dec 2026,
total billed ₹11.20 crore.

## OLAP Operations

| Operation | Meaning | In the dashboard | API |
|---|---|---|---|
| **Slice** | Fix one dimension | City dropdown → towers rescale | `GET /api/slice?city=Jaipur` |
| **Dice** | Fix several dimensions | City + metric together; heatmap cell | `GET /api/dice?city=Jaipur&department=Cardiology` |
| **Roll-up** | Aggregate to a higher level | All Cities; Bill by Department | `GET /api/rollup?by=department` |
| **Drill-down** | Go deeper | Admissions by Month | `GET /api/drilldown?year=2026` |

## API Map

| Endpoint | Returns | Used by |
|---|---|---|
| `GET /` | The dashboard page | Browser |
| `GET /api/health` | `{status, database, fact_rows}` | Pre-demo check |
| `GET /api/cube` | Full cube: departments, cities, department×city matrix, monthly admissions, KPIs | Dashboard on load |
| `GET /api/slice?city=` or `?department=` | Measures grouped by the other dimension | Slice demo |
| `GET /api/dice?city=&department=&insurance=&room=&diagnosis=&year=&month=` | One aggregated cell | Dice demo |
| `GET /api/rollup?by=department\|city\|insurance\|room\|diagnosis\|year` | Totals per level | Roll-up demo |
| `GET /api/drilldown?year=` / `?year=&month=` / `?department=` | Month, day, or diagnosis breakdown | Drill-down demo |

Every measure set is the same: `patients`, `bill`, `avg_stay`, `admitted`.

Example:

```bash
curl "http://localhost:5000/api/dice?city=Jaipur&department=Cardiology"
```

```json
{
  "operation": "dice",
  "fixed": {"city": "Jaipur", "department": "Cardiology"},
  "result": {"patients": 5, "bill": 323500, "avg_stay": 15.5, "admitted": 3}
}
```

## Dashboard Representations

- **3D department cube** (Three.js) — one tower per department; height is the
  selected measure (patients, total bill, avg stay). Slicing by city animates
  heights and fades empty cells. Drag to orbit, scroll to zoom, click a tower
  for its detail card.
- **Heatmap** — department × city patient matrix (dice view).
- **Line chart** — admissions by month (drill-down).
- **Bar chart** — total bill by department (roll-up).
- **Donut chart** — insurance mix.
- **Insights panel** — highest revenue department, highest patient load,
  longest average stay, revenue at risk.
- Every chart expands to a full-size view on click.
- If the API is unreachable, the dashboard falls back to an embedded snapshot
  of the same cube, so the demo never opens blank.

## Key Findings From the Data

- **General Medicine** earns the most: ₹1.20 crore from 87 patients.
- **Gastroenterology** carries the highest load: 93 patients.
- **Gynecology** patients stay longest: 11.3 days on average.
- **₹2.82 crore** (233 patients) is stuck in pending insurance verification —
  the single biggest revenue risk in the data.
- Admissions peak in March (50) and May (48), useful for staffing plans.

## How to Run

Prerequisites: PostgreSQL, Python 3.10+.

```bash
# 1. Create the warehouse
psql -U postgres -c "CREATE DATABASE hospital_dw;"
psql -U postgres -d hospital_dw -f schema.sql

# 2. Load data through ETL
pip install pandas psycopg2-binary
python etl.py            # prints: Loaded fact rows: 883

# 3. (Optional) OLAP queries + materialized cube view
psql -U postgres -d hospital_dw -f olap_queries.sql

# 4. Start the API + dashboard
pip install flask flask-cors psycopg2-binary
python app.py            # set your PostgreSQL password in CONFIG first
```

Open <http://localhost:5000>. Health check: <http://localhost:5000/api/health>
should report `"fact_rows": 883`.

> The dashboard loads Tailwind, Three.js and Chart.js from CDNs, so it needs
> internet on first load.

## Project Structure

```text
hospital-olap/
├── hospital_data_final.csv     # cleaned source data (883 rows)
├── schema.sql                  # star schema DDL
├── etl.py                      # extract → transform → load
├── olap_queries.sql            # slice/dice/roll-up/cube SQL + materialized view
├── app.py                      # Flask OLAP API (readable, sectioned)
├── hospital-olap-dashboard.html# single-file dashboard
├── requirements.txt
└── README.md
```

## Design Notes

- **Why PostgreSQL as the warehouse:** at this scale a star schema with
  `GROUP BY`/`ROLLUP`/`CUBE` and a materialized view is a complete OLAP layer.
  The same model maps directly to columnar warehouses (BigQuery, Snowflake,
  ClickHouse) when data grows.
- **Why an API layer:** browsers cannot talk to PostgreSQL directly. Flask
  owns the SQL; the dashboard only renders JSON. This is the same separation
  BI tools like Metabase and Power BI sit on.
- **No simulated realtime:** the data is historical, so the dashboard shows
  operations on current data only — no invented admissions.
- **Readable code:** both `app.py` and the dashboard are sectioned with
  comments marking what to change where, because the dashboard is expected to
  change often.

## Roadmap

- Connect a live admission feed so the cube refreshes as data arrives.
- Add doctor and diagnosis dimensions to the dashboard controls.
- Forecast next-month patient load per department (ML layer on the cube).
- Deploy the API and warehouse so the dashboard is publicly reachable.
