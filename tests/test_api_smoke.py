import os
import unittest
from unittest.mock import patch

os.environ["SECRET_KEY_AUTH"] = "test-secret-key-for-auth-tests-only-123456"
os.environ["PROVISIONING_API_KEY"] = "test-provisioning-key-for-auth-tests-123456"
os.environ["ADMIN_API_KEY"] = "test-admin-key-for-auth-tests-only-1234567890"
os.environ["DATABASE_URL"] = "sqlite:///./smoke_tests.db"

from fastapi.testclient import TestClient

from app.auth.password import hash_password
from app.db import models
from app.db.session import Base, SessionLocal, engine
from app.main import app

PROVISIONING_KEY = os.environ["PROVISIONING_API_KEY"]
ADMIN_KEY = os.environ["ADMIN_API_KEY"]


class ApiSmokeTests(unittest.TestCase):
    """End-to-end checks against the real FastAPI app + a throwaway sqlite
    DB. WireGuard subprocess calls are mocked here so these tests run
    anywhere (no live `wg0` interface required); the real `wg` binary is
    exercised separately by the auth tests' lower-level checks and by the
    manual curl walkthrough in README.md.
    """

    @classmethod
    def setUpClass(cls):
        if engine.dialect.name != "sqlite":
            raise RuntimeError("API smoke tests must use their isolated SQLite database")
        Base.metadata.create_all(bind=engine)  # sqlite fixture DB only
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        Base.metadata.drop_all(bind=engine)

    def setUp(self):
        self.db = SessionLocal()

    def tearDown(self):
        self.db.query(models.User).delete()
        self.db.query(models.Server).delete()
        self.db.commit()
        self.db.close()

    def _create_server(self):
        server = models.Server(
            name="test-node",
            country="NL",
            city="Amsterdam",
            endpoint="vpn.example.com",
            port=51820,
            public_key="server-public-key",
            dns="1.1.1.1",
        )
        self.db.add(server)
        self.db.commit()
        self.db.refresh(server)
        return server

    def test_health(self):
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["success"])

    def test_servers_require_admin_key_not_provisioning_key(self):
        payload = {
            "name": "n1", "country": "NL", "city": "Amsterdam",
            "endpoint": "vpn1.example.com", "port": 51820,
            "public_key": "pk1", "dns": "1.1.1.1",
        }
        no_key = self.client.post("/servers/", json=payload)
        self.assertEqual(no_key.status_code, 401)

        wrong_key = self.client.post(
            "/servers/", json=payload, headers={"X-Provisioning-Key": PROVISIONING_KEY}
        )
        self.assertEqual(wrong_key.status_code, 401)

        ok = self.client.post("/servers/", json=payload, headers={"X-Admin-Key": ADMIN_KEY})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["endpoint"], "vpn1.example.com")

    def test_login_rejects_unknown_user_with_generic_error(self):
        resp = self.client.post("/auth/login", json={"username": "nobody", "password": "whatever123456"})
        self.assertEqual(resp.status_code, 401)
        self.assertNotIn("traceback", resp.text.lower())

    def test_login_then_authenticated_status_check(self):
        user = models.User(username="alice", password_hash=hash_password("correct-horse-battery"))
        self.db.add(user)
        self.db.commit()

        login = self.client.post("/auth/login", json={"username": "alice", "password": "correct-horse-battery"})
        self.assertEqual(login.status_code, 200)
        token = login.json()["access_token"]

        with patch("app.services.user_service.getstatus", return_value=None):
            status = self.client.post("/users/getstatus", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(status.status_code, 200)
        self.assertFalse(status.json()["data"]["status"])

        no_auth = self.client.post("/users/getstatus")
        self.assertEqual(no_auth.status_code, 401)

    def test_provisioning_generates_config_without_real_wg_interface(self):
        server = self._create_server()
        fake_keys = {"private": "fake-private-key", "public": "fake-public-key"}

        with patch("app.services.user_service.generate_keys", return_value=fake_keys):
            resp = self.client.post(
                "/users/gitconfig",
                json={"serverid": server.id, "username": "bob1234", "password": "a-strong-password"},
                headers={"X-Provisioning-Key": PROVISIONING_KEY},
            )

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["success"])
        self.assertIn("PrivateKey = fake-private-key", body["data"]["config"])
        self.assertIn("PublicKey = server-public-key", body["data"]["config"])
        self.assertIn("Endpoint = vpn.example.com:51820", body["data"]["config"])
        self.assertIn("DNS = 1.1.1.1", body["data"]["config"])

        created = self.db.query(models.User).filter_by(username="bob1234").first()
        self.assertIsNotNone(created)
        self.assertEqual(created.public_key, "fake-public-key")
        self.assertNotEqual(created.ip_address, "10.10.0.1/32")
        self.assertTrue(created.ip_address.startswith("10.10.0."))
        # The private key is returned to the caller once, never stored.
        self.assertFalse(hasattr(models.User, "private_key"))

        self.db.refresh(server)
        self.assertEqual(server.current_users, 1)

    def test_logout_revokes_active_bearer_token(self):
        user = models.User(username="dave123", password_hash=hash_password("correct-horse-battery"))
        self.db.add(user)
        self.db.commit()

        login = self.client.post("/auth/login", json={"username": "dave123", "password": "correct-horse-battery"})
        token = login.json()["access_token"]

        logout = self.client.post("/auth/logout", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(logout.status_code, 200)
        self.assertTrue(logout.json()["data"]["logged_out"])

        after_logout = self.client.post("/users/getstatus", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(after_logout.status_code, 401)

    def test_connect_without_a_live_wg_interface_fails_cleanly(self):
        # Exercises the real wireguard_service against the sandbox's `wg`
        # binary, which has no wg0 interface -- this proves the explicit
        # WireGuardCommandError -> HTTP 502 path works end to end, with no
        # raw system error text reaching the client.
        server = self._create_server()
        user = models.User(
            username="carol123",
            password_hash=hash_password("another-strong-pass"),
            public_key="carol-public-key",
            ip_address="10.10.0.1/32",
            server_id=server.id,
        )
        self.db.add(user)
        self.db.commit()

        login = self.client.post(
            "/auth/login", json={"username": "carol123", "password": "another-strong-pass"}
        )
        token = login.json()["access_token"]

        resp = self.client.post(
            "/users/connect",
            json={"serverid": server.id},
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(resp.status_code, 502)
        self.assertEqual(resp.json()["error"], "Unable to connect VPN peer")

    def test_health_reports_wireguard_state_separately(self):
        with patch("app.api.routes_health.interface_is_up", return_value=False):
            resp = self.client.get("/health")
        body = resp.json()
        self.assertTrue(body["success"])  # DB is fine, so the API is healthy
        self.assertEqual(body["data"]["wireguard"], "unavailable")

        with patch("app.api.routes_health.interface_is_up", return_value=True):
            self.assertEqual(self.client.get("/health").json()["data"]["wireguard"], "ok")

    def test_startup_restores_only_active_peers(self):
        from app.services.user_service import restore_active_peers

        server = self._create_server()
        self.db.add_all([
            models.User(username="on1", password_hash="x", public_key="pk-on",
                        ip_address="10.10.0.2/32", peer_enabled=True, server_id=server.id),
            # Online at the last read but explicitly disconnected since:
            # must not come back.
            models.User(username="off1", password_hash="x", public_key="pk-off",
                        ip_address="10.10.0.3/32", peer_enabled=False, is_active=True,
                        server_id=server.id),
        ])
        self.db.commit()

        with patch("app.services.user_service.add_peer") as add_peer:
            restored = restore_active_peers(self.db)

        self.assertEqual(restored, 1)
        add_peer.assert_called_once_with("pk-on", "10.10.0.2/32")

    def test_stale_handshake_status_read_does_not_drop_peer_from_restore(self):
        """A phone asleep > ONLINE_HANDSHAKE_SECONDS must still be restored
        onto wg0 after a reboot: only /users/disconnect may drop it."""
        import time

        from app.services.user_service import restore_active_peers

        server = self._create_server()
        user = models.User(
            username="sleepy1",
            password_hash=hash_password("correct-horse-battery"),
            public_key="pk-sleepy",
            ip_address="10.10.0.4/32",
            server_id=server.id,
        )
        self.db.add(user)
        self.db.commit()
        token = self.client.post(
            "/auth/login", json={"username": "sleepy1", "password": "correct-horse-battery"}
        ).json()["access_token"]
        auth = {"Authorization": f"Bearer {token}"}

        with patch("app.services.user_service.add_peer"):
            connect = self.client.post("/users/connect", json={"serverid": server.id}, headers=auth)
        self.assertEqual(connect.status_code, 200)

        stale_peer = {
            "public_key": "pk-sleepy", "endpoint": "198.51.100.7:4242",
            "allowed_ip": "10.10.0.4/32",
            "last_handshake": int(time.time()) - 3600,  # an hour asleep
            "rx_bytes": 1000, "tx_bytes": 2000,
        }
        with patch("app.services.user_service.getstatus", return_value=stale_peer):
            status = self.client.post("/users/getstatus", headers=auth).json()["data"]
        self.assertFalse(status["status"])        # device is offline...
        self.assertTrue(status["peer_enabled"])   # ...but its peer stays enabled

        # Same with the peer missing from wg0 entirely (e.g. right after a reboot).
        with patch("app.services.user_service.getstatus", return_value=None):
            self.client.post("/users/getstatus", headers=auth)

        with patch("app.services.user_service.add_peer") as add_peer:
            restored = restore_active_peers(self.db)
        self.assertEqual(restored, 1)
        add_peer.assert_called_once_with("pk-sleepy", "10.10.0.4/32")

        # An explicit disconnect is the only thing that removes it from restore.
        with patch("app.services.user_service.disconnect_peer",
                   return_value={"success": True, "data": None, "error": None}):
            self.assertEqual(self.client.post("/users/disconnect", headers=auth).status_code, 200)
        with patch("app.services.user_service.add_peer") as add_peer:
            self.assertEqual(restore_active_peers(self.db), 0)
        add_peer.assert_not_called()

    def test_delete_server_with_users_is_rejected(self):
        server = self._create_server()
        self.db.add(models.User(username="erin123", password_hash="x", server_id=server.id))
        self.db.commit()

        resp = self.client.delete(f"/servers/{server.id}", headers={"X-Admin-Key": ADMIN_KEY})
        self.assertEqual(resp.status_code, 409)


if __name__ == "__main__":
    unittest.main()
