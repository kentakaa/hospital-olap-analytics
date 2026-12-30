"""
CityCare Hospital — OLAP Cube Backend (Flask)
==============================================
Serves the dashboard and answers OLAP questions from the PostgreSQL
data warehouse (hospital_dw, star schema).

OLAP operations exposed as APIs:
  Slice      -> one dimension fixed        GET /api/slice?city=Jaipur
  Dice       -> several dimensions fixed   GET /api/dice?city=Jaipur&department=Cardiology
  Roll-up    -> aggregate to a higher level GET /api/rollup?by=department
  Drill-down -> go deeper                  GET /api/drilldown?year=2026
  Full cube  -> everything the UI needs    GET /api/cube

Run:
  pip install flask flask-cors psycopg2-binary
  python app.py
  open http://localhost:5000
"""

import os

import psycopg2
import psycopg2.extras
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

# ----------------------------------------------------------------------
# 1. CONFIG — change only this block
# ----------------------------------------------------------------------
DB = dict(
    host="localhost",
    dbname="hospital_dw",
    user="postgres",
    password="root",  # <-- apna PostgreSQL password yahan likho
    port=5432,
)
DASHBOARD_FILE = "hospital-olap-dashboard.html"
PORT = 5000

app = Flask(__name__)
CORS(app)  # dashboard alag port se khule tab bhi API chalegi


# ----------------------------------------------------------------------
# 2. DATABASE HELPERS
# ----------------------------------------------------------------------
def query(sql, params=()):
    """Run a SELECT and return a list of dicts."""
    conn = psycopg2.connect(**DB)
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, params)
            return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()


def one(sql, params=()):
    rows = query(sql, params)
    return rows[0] if rows else {}


# Base join: fact table + every dimension. Har OLAP query yahin se banti hai.
BASE_JOIN = """
    FROM fact_admissions f
    JOIN dim_date       dt ON f.date_id       = dt.date_id
    JOIN dim_patient    p  ON f.patient_key   = p.patient_key
    JOIN dim_department d  ON f.department_id = d.department_id
    JOIN dim_diagnosis  dg ON f.diagnosis_id  = dg.diagnosis_id
    JOIN dim_room       r  ON f.room_id       = r.room_id
    JOIN dim_insurance  i  ON f.insurance_id  = i.insurance_id
"""

MEASURES = """
    COUNT(*)                              AS patients,
    COALESCE(SUM(f.bill_amount), 0)::bigint AS bill,
    ROUND(AVG(f.stay_days)::numeric, 1)   AS avg_stay,
    COUNT(*) FILTER (WHERE NOT f.is_discharged) AS admitted
"""


# ----------------------------------------------------------------------
# 3. DASHBOARD + HEALTH
# ----------------------------------------------------------------------
@app.route("/")
def dashboard():
    """Serve the single-file dashboard from this folder."""
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)), DASHBOARD_FILE)


@app.route("/api/health")
def health():
    """Demo se pehle check: database judaa hai ya nahi."""
    try:
        row = one("SELECT COUNT(*) AS fact_rows FROM fact_admissions")
        return jsonify(status="ok", database=DB["dbname"], fact_rows=row["fact_rows"])
    except Exception as e:
        return jsonify(status="error", message=str(e)), 500


# ----------------------------------------------------------------------
# 4. FULL CUBE — dashboard ka main data
#    Shape WAREHOUSE_SNAPSHOT jaisa hai, frontend bina badle chalega.
# ----------------------------------------------------------------------
@app.route("/api/cube")
def cube():
    departments = query(f"""
        SELECT d.department_name AS name, {MEASURES}
        {BASE_JOIN}
        GROUP BY d.department_name
        ORDER BY patients DESC
    """)

    cities = [r["city"] for r in query(
        "SELECT DISTINCT city FROM dim_patient ORDER BY city")]

    # matrix[department][city] = [patients, bill]  (slice/dice ke liye)
    matrix = {}
    for r in query(f"""
        SELECT d.department_name AS dept, p.city AS city,
               COUNT(*) AS patients, SUM(f.bill_amount)::bigint AS bill
        {BASE_JOIN}
        GROUP BY d.department_name, p.city
    """):
        matrix.setdefault(r["dept"], {})[r["city"]] = [r["patients"], r["bill"]]

    monthly_rows = query(f"""
        SELECT dt.year, dt.month, COUNT(*) AS admissions
        {BASE_JOIN}
        GROUP BY dt.year, dt.month
        ORDER BY dt.year, dt.month
    """)[-12:]

    kpi = one(f"""
        SELECT COUNT(*) AS patients,
               SUM(f.bill_amount)::bigint AS bill,
               COUNT(*) FILTER (WHERE i.insurance_status = 'Pending Verification') AS pending,
               COALESCE(SUM(f.bill_amount) FILTER
                   (WHERE i.insurance_status = 'Pending Verification'), 0)::bigint AS pending_bill,
               COUNT(*) FILTER (WHERE NOT f.is_discharged) AS admitted,
               ROUND(AVG(f.stay_days)::numeric, 1) AS avg_stay
        {BASE_JOIN}
    """)

    return jsonify(
        departments=[{
            "name": d["name"], "patients": d["patients"], "bill": d["bill"],
            "avgStay": float(d["avg_stay"] or 0), "admitted": d["admitted"],
        } for d in departments],
        cities=cities,
        matrix=matrix,
        months=[f"{r['year']}-{r['month']:02d}" for r in monthly_rows],
        monthly=[r["admissions"] for r in monthly_rows],
        kpi={
            "patients": kpi["patients"], "bill": kpi["bill"],
            "pending": kpi["pending"], "pendingBill": kpi["pending_bill"],
            "admitted": kpi["admitted"], "avgStay": float(kpi["avg_stay"] or 0),
        },
    )


# ----------------------------------------------------------------------
# 5. OLAP OPERATIONS — slice, dice, roll-up, drill-down
# ----------------------------------------------------------------------
@app.route("/api/slice")
def slice_cube():
    """SLICE: ek dimension fix karo.  /api/slice?city=Jaipur
       Ya /api/slice?department=Cardiology"""
    city = request.args.get("city")
    department = request.args.get("department")
    if city:
        rows = query(f"""
            SELECT d.department_name AS name, {MEASURES}
            {BASE_JOIN} WHERE p.city = %s
            GROUP BY d.department_name ORDER BY patients DESC
        """, (city,))
        return jsonify(operation="slice", fixed={"city": city}, rows=rows)
    if department:
        rows = query(f"""
            SELECT p.city AS name, {MEASURES}
            {BASE_JOIN} WHERE d.department_name = %s
            GROUP BY p.city ORDER BY patients DESC
        """, (department,))
        return jsonify(operation="slice", fixed={"department": department}, rows=rows)
    return jsonify(error="city ya department do, jaise /api/slice?city=Jaipur"), 400


@app.route("/api/dice")
def dice_cube():
    """DICE: kai dimension ek saath fix.  /api/dice?city=Jaipur&department=Cardiology
       Optional: &insurance=Insured  &room=ICU  &year=2026"""
    filters, params = [], []
    mapping = {  # query param -> column
        "city": "p.city", "department": "d.department_name",
        "insurance": "i.insurance_status", "room": "r.room_type",
        "diagnosis": "dg.disease", "year": "dt.year", "month": "dt.month",
    }
    fixed = {}
    for param, column in mapping.items():
        value = request.args.get(param)
        if value:
            filters.append(f"{column} = %s")
            params.append(int(value) if param in ("year", "month") else value)
            fixed[param] = value
    if not filters:
        return jsonify(error="kam se kam ek filter do"), 400
    row = one(f"SELECT {MEASURES} {BASE_JOIN} WHERE " + " AND ".join(filters), params)
    return jsonify(operation="dice", fixed=fixed, result=row)


@app.route("/api/rollup")
def rollup():
    """ROLL-UP: upar ke level par jodo.  /api/rollup?by=department
       by = department | city | insurance | room | diagnosis | year"""
    levels = {
        "department": "d.department_name", "city": "p.city",
        "insurance": "i.insurance_status", "room": "r.room_type",
        "diagnosis": "dg.disease", "year": "dt.year",
    }
    by = request.args.get("by", "department")
    if by not in levels:
        return jsonify(error=f"by inmein se ho: {', '.join(levels)}"), 400
    rows = query(f"""
        SELECT {levels[by]} AS name, {MEASURES}
        {BASE_JOIN} GROUP BY {levels[by]} ORDER BY patients DESC
    """)
    return jsonify(operation="rollup", by=by, rows=rows)


@app.route("/api/drilldown")
def drilldown():
    """DRILL-DOWN: gehra jao.  /api/drilldown?year=2026  (saal -> mahina)
       /api/drilldown?year=2026&month=3  (mahina -> din)
       /api/drilldown?department=Cardiology  (department -> diagnosis)"""
    year, month = request.args.get("year"), request.args.get("month")
    department = request.args.get("department")
    if department:
        rows = query(f"""
            SELECT dg.disease AS name, {MEASURES}
            {BASE_JOIN} WHERE d.department_name = %s
            GROUP BY dg.disease ORDER BY patients DESC
        """, (department,))
        return jsonify(operation="drilldown", path=["department", "diagnosis"],
                       fixed={"department": department}, rows=rows)
    if year and month:
        rows = query(f"""
            SELECT dt.day AS name, {MEASURES}
            {BASE_JOIN} WHERE dt.year = %s AND dt.month = %s
            GROUP BY dt.day ORDER BY dt.day
        """, (int(year), int(month)))
        return jsonify(operation="drilldown", path=["year", "month", "day"],
                       fixed={"year": year, "month": month}, rows=rows)
    if year:
        rows = query(f"""
            SELECT dt.month AS name, {MEASURES}
            {BASE_JOIN} WHERE dt.year = %s
            GROUP BY dt.month ORDER BY dt.month
        """, (int(year),))
        return jsonify(operation="drilldown", path=["year", "month"],
                       fixed={"year": year}, rows=rows)
    return jsonify(error="year ya department do"), 400


# ----------------------------------------------------------------------
# 6. RUN
# ----------------------------------------------------------------------
if __name__ == "__main__":
    print(f"CityCare OLAP backend -> http://localhost:{PORT}")
    print(f"Health check          -> http://localhost:{PORT}/api/health")
    app.run(host="127.0.0.1", port=PORT, debug=True)
