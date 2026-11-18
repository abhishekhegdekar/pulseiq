"""Sign-in for the demo users (Task 18). Passwords are NEVER in the repository.

Each password is stored only as a salted PBKDF2 hash in the host's secret store (Streamlit Cloud: App settings ->
Secrets) or, on a laptop, in .streamlit/secrets.toml, which .gitignore keeps out of Git:

    [auth]
    "hr.demo" = "pbkdf2_sha256$200000$<salt>$<hash>"

Make a hash (the password is typed, not shown, and not saved anywhere):

    python -m dashboard.auth

If no [auth] section exists, sign-in is switched off and everyone gets the guest (executive) view.
"""
import getpass
import hashlib
import hmac
import secrets as pysecrets

ALGO, ITERATIONS = "pbkdf2_sha256", 200_000


def make_hash(password: str, salt: str = None, iterations: int = ITERATIONS) -> str:
    salt = salt or pysecrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), iterations).hex()
    return f"{ALGO}${iterations}${salt}${digest}"


def verify(password: str, stored: str) -> bool:
    try:
        algo, iterations, salt, digest = stored.split("$")
        if algo != ALGO:
            return False
        check = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations)).hex()
        return hmac.compare_digest(check, digest)
    except (ValueError, AttributeError):
        return False


def configured_hashes(secrets) -> dict:
    """{username: hash} from st.secrets, or {} when sign-in is not configured."""
    try:
        return {k: str(v) for k, v in dict(secrets["auth"]).items()}
    except Exception:          # no secrets file, or no [auth] section
        return {}


if __name__ == "__main__":
    user = input("Username (for example hr.demo): ").strip()
    pw = getpass.getpass("Password (not shown): ")
    if len(pw) < 10:
        raise SystemExit("Use at least 10 characters.")
    print(f'\nPaste this line under [auth] in the secret store:\n"{user}" = "{make_hash(pw)}"')
