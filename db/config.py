"""Central settings. Change paths / database / passwords here only."""
import os

# Project root (the folder that contains main.py)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# --- PostgreSQL (local PC for now; change host/port/password when moving to the server) ---
DB_CONFIG = {
    "host": "localhost",
    "port": 5433,
    "dbname": "db_sales_prod_report",
    "user": "postgres",
    "password": "password",
}

# --- Legacy DBF folders ---
DBF_PATH_SERVER = r"\\system-server\SYSTEM-NEW-OLD"   # formula + production tables
DBF_PATH_SALES = r"D:\sims db"                        # delivery (sales) tables

# --- Text files read by the app (in the project root) ---
EMAIL_CREDENTIALS_FILE = os.path.join(BASE_DIR, "email_credentials.txt")
PROCESS_LIST_FILE = os.path.join(BASE_DIR, "customer_processes.txt")

# --- Application icon (in the assets folder) ---
ICON_FILE = os.path.join(BASE_DIR, "assets", "icon.ico")
ICON_PNG = os.path.join(BASE_DIR, "assets", "icon.png")

# --- Email ---
DEFAULT_SUBJECT = "Monthly Report"
SEND_PASSWORD = "**ITADMIN**"      # typed by the user to be allowed to send the email
SMTP_VERIFY_CERT = True            # set False only if the mail server certificate is rejected

# --- Departments (a user's department is set in the database by IT) ---
DEPARTMENTS = ("Prod", "Sales", "Admin")
DEPARTMENT_REPORTS = {
    "Prod": ["formula", "production"],
    "Sales": ["sales"],
    "Admin": ["formula", "production", "sales"],
}
