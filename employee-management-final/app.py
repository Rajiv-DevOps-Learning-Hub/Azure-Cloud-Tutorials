import os
from decimal import Decimal
from flask import Flask, render_template, request, redirect, url_for, flash
import pymssql

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "replace-this-in-azure-app-settings")

DB_SERVER = os.getenv("DB_SERVER", "sqlserver-lab-rajiv.database.windows.net")
DB_NAME = os.getenv("DB_NAME", "AppServiceDB")
DB_USER = os.getenv("DB_USER", "")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_PORT = int(os.getenv("DB_PORT", "1433"))

def get_connection():
    if not DB_USER or not DB_PASSWORD:
        raise RuntimeError("Database credentials are not configured in App Service application settings.")
    return pymssql.connect(
        server=DB_SERVER,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
        port=DB_PORT,
        login_timeout=15,
        timeout=30,
        encryption="require",
        as_dict=True,
    )

def fetch_dashboard_data():
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT EmployeeID, EmployeeName, Department, Salary
            FROM dbo.Employees
            ORDER BY EmployeeID DESC
        """)
        employees = cur.fetchall()
        cur.execute("""
            SELECT COUNT(*) AS employee_count,
                   COALESCE(SUM(Salary), 0) AS salary_total,
                   COUNT(DISTINCT Department) AS department_count,
                   COALESCE(AVG(CAST(Salary AS BIGINT)), 0) AS average_salary
            FROM dbo.Employees
        """)
        stats = cur.fetchone()
        return employees, stats
    finally:
        conn.close()

@app.route("/")
def dashboard():
    db_connected = False
    employees = []
    stats = {"employee_count": 0, "salary_total": 0, "department_count": 0, "average_salary": 0}
    db_error = None
    try:
        employees, stats = fetch_dashboard_data()
        db_connected = True
    except Exception as exc:
        db_error = str(exc)
    return render_template(
        "dashboard.html",
        employees=employees[:5],
        stats=stats,
        db_connected=db_connected,
        db_error=db_error,
    )

@app.route("/employees")
def employees():
    try:
        records, _ = fetch_dashboard_data()
        return render_template("employees.html", employees=records)
    except Exception as exc:
        flash(f"Could not load employees: {exc}", "danger")
        return render_template("employees.html", employees=[])

@app.route("/employees/add", methods=["POST"])
def add_employee():
    name = request.form.get("employee_name", "").strip()
    department = request.form.get("department", "").strip()
    salary_raw = request.form.get("salary", "").strip()

    if not name or not department or not salary_raw:
        flash("Please complete all fields.", "warning")
        return redirect(url_for("employees"))

    if len(name) > 100 or len(department) > 50:
        flash("Name must be 100 characters or less and department 50 characters or less.", "warning")
        return redirect(url_for("employees"))

    try:
        salary = int(salary_raw)
        if salary < 0:
            raise ValueError()
    except ValueError:
        flash("Enter a valid non-negative whole-number salary.", "warning")
        return redirect(url_for("employees"))

    conn = None
    try:
        conn = get_connection()
        cur = conn.cursor()
        # EmployeeID is not an IDENTITY column in this existing table.
        # Lock the table while allocating the next ID to avoid duplicate IDs.
        cur.execute("""
            SELECT ISNULL(MAX(EmployeeID), 0) + 1 AS next_id
            FROM dbo.Employees WITH (TABLOCKX, HOLDLOCK)
        """)
        next_id = cur.fetchone()["next_id"]
        cur.execute("""
            INSERT INTO dbo.Employees (EmployeeID, EmployeeName, Department, Salary)
            VALUES (%s, %s, %s, %s)
        """, (next_id, name, department, salary))
        conn.commit()
        flash(f"{name} was added successfully (Employee ID: {next_id}).", "success")
    except Exception as exc:
        if conn:
            conn.rollback()
        flash(f"Insert failed: {exc}", "danger")
    finally:
        if conn:
            conn.close()

    return redirect(url_for("employees"))

@app.route("/health")
def health():
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT DB_NAME() AS database_name, 1 AS result")
        row = cur.fetchone()
        conn.close()
        return {"status": "connected", "database": row["database_name"]}, 200
    except Exception as exc:
        return {"status": "error", "message": str(exc)}, 503

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
