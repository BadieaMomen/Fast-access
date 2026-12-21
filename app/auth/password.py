from passlib.context import CryptContext
from passlib.exc import UnknownHashError

pwd_context = CryptContext(
    schemes=["pbkdf2_sha256"],
    pbkdf2_sha256__default_rounds=600_000,
    deprecated="auto",
)

def hash_password(password: str):
    if not password:
        raise ValueError("Password is empty")
    return pwd_context.hash(password)

def verify_password(
    plain_password: str,
    hashed_password: str
):
    if not plain_password or not hashed_password:
        return False
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except UnknownHashError:
        return False