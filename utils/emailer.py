"""Reads the sender credentials file and sends the report email over SMTP_SSL."""
import re
import smtplib
import ssl
from email.message import EmailMessage

from db.config import EMAIL_CREDENTIALS_FILE, SMTP_VERIFY_CERT

XLSX_SUBTYPE = "vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_EMAIL_RE = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")
REQUIRED_KEYS = ["from_email", "from_email_password", "smtp_name", "port_number_for_SMTP_SSL"]


def load_credentials(path=EMAIL_CREDENTIALS_FILE):
    """Parse the `key = value` text file (quotes around values are optional)."""
    values = {}
    with open(path, "r", encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            values[key.strip()] = value
    missing = [k for k in REQUIRED_KEYS if not values.get(k)]
    if missing:
        raise ValueError("email_credentials.txt is missing: " + ", ".join(missing))
    try:
        values["port_number_for_SMTP_SSL"] = int(values["port_number_for_SMTP_SSL"])
    except ValueError:
        raise ValueError("port_number_for_SMTP_SSL in email_credentials.txt must be a number")
    return values


def parse_recipients(text):
    """Split 'a@x.com, b@y.com' into (valid addresses, invalid entries)."""
    valid, invalid = [], []
    for part in re.split(r"[,;]", text or ""):
        part = part.strip()
        if not part:
            continue
        (valid if _EMAIL_RE.match(part) else invalid).append(part)
    return valid, invalid


def send_report_email(credentials, to_list, cc_list, subject, body, attachments):
    """attachments: list of (file_name, bytes)."""
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = credentials["from_email"]
    msg["To"] = ", ".join(to_list)
    if cc_list:
        msg["Cc"] = ", ".join(cc_list)
    msg.set_content(body or "")
    for file_name, data in attachments:
        msg.add_attachment(data, maintype="application", subtype=XLSX_SUBTYPE, filename=file_name)

    context = ssl.create_default_context()
    if not SMTP_VERIFY_CERT:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE

    with smtplib.SMTP_SSL(credentials["smtp_name"], credentials["port_number_for_SMTP_SSL"],
                          context=context, timeout=60) as server:
        server.login(credentials["from_email"], credentials["from_email_password"])
        server.send_message(msg, to_addrs=to_list + cc_list)
