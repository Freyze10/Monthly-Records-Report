"""Sign-up and login. Passwords are stored as plain text (as requested); all password
handling is in the two functions below so hashing can be added in one place later."""
import psycopg2.errors

from db.database import get_connection
from services import audit


class AuthError(Exception):
    pass


class UsernameTakenError(Exception):
    pass


def _store_password(plain):
    return plain


def _password_matches(stored, supplied):
    return stored == supplied


def register_user(username, password, full_name):
    """Create an account with no department; IT sets the department in the database."""
    username, full_name = username.strip(), full_name.strip()
    if not full_name:
        raise AuthError("Enter your name.")
    if not username or " " in username:
        raise AuthError("Username is required and cannot contain spaces.")
    if not password:
        raise AuthError("Enter a password.")

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO users (username, password, full_name) VALUES (%s, %s, %s) RETURNING id",
                (username, _store_password(password), full_name),
            )
            user_id = cur.fetchone()[0]
        conn.commit()
    except psycopg2.errors.UniqueViolation:
        conn.rollback()
        raise UsernameTakenError("That username is already taken.")
    finally:
        conn.close()
    audit.log("SIGNUP", f"New account '{username}' ({full_name})", user_id)
    return user_id


def authenticate(username, password):
    """Return the user dict, or raise AuthError with a message safe to show on screen."""
    username = username.strip()
    if not username or not password:
        raise AuthError("Enter your username and password.")

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, username, password, full_name, department FROM users "
                "WHERE LOWER(username) = LOWER(%s)", (username,))
            row = cur.fetchone()
    finally:
        conn.close()

    invalid = "Invalid username or password."
    if row is None:
        audit.log("LOGIN_FAILED", f"Unknown username '{username[:50]}'")
        raise AuthError(invalid)
    user_id, db_username, stored, full_name, department = row
    if not _password_matches(stored, password):
        audit.log("LOGIN_FAILED", "Wrong password", user_id)
        raise AuthError(invalid)
    if not department:
        audit.log("LOGIN_BLOCKED", "No department assigned yet", user_id)
        raise AuthError("Your account has no department yet. Please ask IT to assign one.")
    # audit.log("LOGIN", "", user_id)
    return {"id": user_id, "username": db_username, "full_name": full_name, "department": department}
