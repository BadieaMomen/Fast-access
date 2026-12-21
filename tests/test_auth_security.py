import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

os.environ["SECRET_KEY_AUTH"] = "test-secret-key-for-auth-tests-only-123456"
os.environ["PROVISIONING_API_KEY"] = "test-provisioning-key-for-auth-tests-123456"
os.environ["ADMIN_API_KEY"] = "test-admin-key-for-auth-tests-only-1234567890"
os.environ["DATABASE_URL"] = "sqlite:///./auth_tests.db"

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from jose import jwt

from app.auth.dependencies import get_current_user, require_admin_key, require_provisioning_key
from app.auth.jwt_handler import ALGORITHM, create_access_token, decode_access_token, hash_token
from app.auth.password import hash_password, verify_password
from app.core.config import ADMIN_API_KEY, PROVISIONING_API_KEY, SECRET_KEY_AUTH


class AuthenticationSecurityTests(unittest.TestCase):
    def test_bearer_authentication_requires_stored_unexpired_token(self):
        token = create_access_token({"id": 7})
        user = SimpleNamespace(id=7, token_hash=hash_token(token))
        db = Mock()
        db.query.return_value.filter_by.return_value.first.return_value = user

        self.assertIs(
            get_current_user(
                HTTPAuthorizationCredentials(scheme="Bearer", credentials=token),
                db,
            ),
            user,
        )

        with self.assertRaises(HTTPException) as missing:
            get_current_user(None, db)
        self.assertEqual(missing.exception.status_code, 401)

        user.token_hash = hash_token("a-different-token")
        with self.assertRaises(HTTPException) as revoked:
            get_current_user(
                HTTPAuthorizationCredentials(scheme="Bearer", credentials=token),
                db,
            )
        self.assertEqual(revoked.exception.status_code, 401)

    def test_database_never_needs_to_store_the_raw_token(self):
        # The whole point of token_hash: even with full read access to the
        # users row, the value stored there cannot be replayed as a bearer
        # token, because get_current_user compares hash(presented) against
        # the stored hash, never the raw value.
        token = create_access_token({"id": 1})
        user = SimpleNamespace(id=1, token_hash=hash_token(token))

        self.assertNotEqual(user.token_hash, token)

    def test_expired_and_legacy_tokens_are_rejected(self):
        expired = jwt.encode({"id": 7, "exp": 1}, SECRET_KEY_AUTH, algorithm=ALGORITHM)
        legacy = jwt.encode({"id": 7}, SECRET_KEY_AUTH, algorithm=ALGORITHM)

        self.assertIsNone(decode_access_token(expired))
        self.assertIsNone(decode_access_token(legacy))

    def test_provisioning_requires_configured_secret(self):
        self.assertTrue(require_provisioning_key(PROVISIONING_API_KEY))
        with self.assertRaises(HTTPException) as invalid:
            require_provisioning_key("wrong-key")
        self.assertEqual(invalid.exception.status_code, 401)

    def test_admin_key_is_distinct_from_provisioning_key(self):
        self.assertTrue(require_admin_key(ADMIN_API_KEY))
        with self.assertRaises(HTTPException):
            require_admin_key(PROVISIONING_API_KEY)
        with self.assertRaises(HTTPException):
            require_admin_key(None)

    def test_password_is_hashed_and_verified(self):
        password = "correct horse battery staple"
        encoded = hash_password(password)

        self.assertNotEqual(encoded, password)
        self.assertTrue(verify_password(password, encoded))
        self.assertFalse(verify_password("incorrect", encoded))


if __name__ == "__main__":
    unittest.main()
