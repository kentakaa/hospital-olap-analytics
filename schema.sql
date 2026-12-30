-- Hospital Data Warehouse: star schema
-- Run inside database hospital_dw

DROP TABLE IF EXISTS fact_admissions CASCADE;
DROP TABLE IF EXISTS dim_date, dim_patient, dim_department, dim_doctor,
                     dim_diagnosis, dim_room, dim_insurance CASCADE;

CREATE TABLE dim_date (
    date_id   SERIAL PRIMARY KEY,
    full_date DATE UNIQUE NOT NULL,
    day       INT, month INT, quarter INT, year INT
);

CREATE TABLE dim_patient (
    patient_key SERIAL PRIMARY KEY,
    age_group   VARCHAR(40),
    gender      VARCHAR(10),
    blood_group VARCHAR(5),
    city        VARCHAR(50),
    UNIQUE (age_group, gender, blood_group, city)
);

CREATE TABLE dim_department (
    department_id   SERIAL PRIMARY KEY,
    department_name VARCHAR(60) UNIQUE NOT NULL
);

CREATE TABLE dim_doctor (
    doctor_id   SERIAL PRIMARY KEY,
    doctor_name VARCHAR(100) UNIQUE NOT NULL
);

CREATE TABLE dim_diagnosis (
    diagnosis_id SERIAL PRIMARY KEY,
    disease      VARCHAR(120) UNIQUE NOT NULL
);

CREATE TABLE dim_room (
    room_id   SERIAL PRIMARY KEY,
    room_type VARCHAR(40) UNIQUE NOT NULL
);

CREATE TABLE dim_insurance (
    insurance_id     SERIAL PRIMARY KEY,
    insurance_status VARCHAR(60) UNIQUE NOT NULL
);

CREATE TABLE fact_admissions (
    admission_id  SERIAL PRIMARY KEY,
    patient_code  VARCHAR(20),
    date_id       INT REFERENCES dim_date(date_id),
    patient_key   INT REFERENCES dim_patient(patient_key),
    department_id INT REFERENCES dim_department(department_id),
    doctor_id     INT REFERENCES dim_doctor(doctor_id),
    diagnosis_id  INT REFERENCES dim_diagnosis(diagnosis_id),
    room_id       INT REFERENCES dim_room(room_id),
    insurance_id  INT REFERENCES dim_insurance(insurance_id),
    patient_status VARCHAR(20),
    age           INT,
    stay_days     INT,
    bill_amount   NUMERIC(12,2),
    bill_per_day  NUMERIC(12,2),
    is_discharged BOOLEAN
);
