"""
ETL: hospital_data_final.csv -> PostgreSQL data warehouse (star schema)

Setup:
    pip install pandas psycopg2-binary
    createdb hospital_dw
    psql -d hospital_dw -f schema.sql

Run:
    python etl.py

Change DB settings below if your PostgreSQL user/password differ.
"""
import pandas as pd
import psycopg2

DB = dict(host="localhost", dbname="hospital_dw", user="postgres", password="root")
CSV_FILE = "hospital_data_final.csv"


def get_or_create(cur, table, id_col, cols, values):
    """Insert a dimension row if missing, return its id."""
    where = " AND ".join(f"{c} IS NOT DISTINCT FROM %s" for c in cols)
    cur.execute(f"SELECT {id_col} FROM {table} WHERE {where}", values)
    row = cur.fetchone()
    if row:
        return row[0]
    placeholders = ", ".join(["%s"] * len(cols))
    cur.execute(
        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders}) RETURNING {id_col}",
        values,
    )
    return cur.fetchone()[0]


def main():
    # ---- Extract ----
    df = pd.read_csv(CSV_FILE, parse_dates=["Admission_Date", "Discharge_Date"])
    print(f"Extracted {len(df)} rows")

    conn = psycopg2.connect(**DB)
    cur = conn.cursor()
    cur.execute("TRUNCATE fact_admissions RESTART IDENTITY CASCADE")

    for _, r in df.iterrows():
        # ---- Transform: dates and derived values ----
        adm = r["Admission_Date"]
        date_id = get_or_create(
            cur, "dim_date", "date_id",
            ["full_date", "day", "month", "quarter", "year"],
            [adm.date(), adm.day, adm.month, (adm.month - 1) // 3 + 1, adm.year],
        )
        patient_key = get_or_create(
            cur, "dim_patient", "patient_key",
            ["age_group", "gender", "blood_group", "city"],
            [r["Age_Group"], r["Gender"], r["Blood_Group"], r["City"]],
        )
        department_id = get_or_create(cur, "dim_department", "department_id",
                                      ["department_name"], [r["Department_Category"]])
        doctor_id = get_or_create(cur, "dim_doctor", "doctor_id",
                                  ["doctor_name"], [r["Consulting_Doctor"]])
        diagnosis_id = get_or_create(cur, "dim_diagnosis", "diagnosis_id",
                                     ["disease"], [r["Diagnosis"]])
        room_id = get_or_create(cur, "dim_room", "room_id",
                                ["room_type"], [r["Room_Type"]])
        insurance_id = get_or_create(cur, "dim_insurance", "insurance_id",
                                     ["insurance_status"], [r["Insurance_Status"]])

        stay = None if pd.isna(r["Length_of_Stay_Days"]) else int(r["Length_of_Stay_Days"])
        per_day = None if pd.isna(r["Bill_Per_Day_INR"]) else float(r["Bill_Per_Day_INR"])

        # ---- Load fact row: only ids and measures ----
        cur.execute(
            """INSERT INTO fact_admissions
               (patient_code, date_id, patient_key, department_id, doctor_id,
                diagnosis_id, room_id, insurance_id, patient_status, age,
                stay_days, bill_amount, bill_per_day, is_discharged)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            [r["Patient_ID"], date_id, patient_key, department_id, doctor_id,
             diagnosis_id, room_id, insurance_id, r["Patient_Status"], int(r["Age"]),
             stay, float(r["Bill_Amount_INR"]), per_day, bool(r["Is_Discharged"])],
        )

    conn.commit()
    cur.execute("SELECT COUNT(*) FROM fact_admissions")
    print("Loaded fact rows:", cur.fetchone()[0])
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
