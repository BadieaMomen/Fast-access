import os
import time
import unittest
from unittest.mock import patch

# Same values as the other test modules: settings are read once per process,
# whichever test module is imported first.
os.environ["SECRET_KEY_AUTH"] = "test-secret-key-for-auth-tests-only-123456"
os.environ["PROVISIONING_API_KEY"] = "test-provisioning-key-for-auth-tests-123456"
os.environ["ADMIN_API_KEY"] = "test-admin-key-for-auth-tests-only-1234567890"
os.environ.setdefault("DATABASE_URL", "sqlite:///./admin_tests.db")

from fastapi.testclient import TestClient

from app.core.config import ADMIN_API_KEY, PROVISIONING_API_KEY
from app.db import models
from app.db.session import Base, SessionLocal, engine
from app.main import app

ADMIN = {"X-Admin-Key": ADMIN_API_KEY}
INTERFACE = {"name": "wg0", "public_key": "server-pub", "listen_port": 51820}


def _peer(key, ip, handshake_age=None, rx=0, tx=0):
    return {
        "public_key": key,
        "endpoint": "198.51.100.7:4242" if handshake_age is not None else None,
        "allowed_ip": ip,
        "last_handshake": int(time.time()) - handshake_age if handshake_age is not None else 0,
        "rx_bytes": rx,
        "tx_bytes": tx,
    }


class AdminApiTests(unittest.TestCase):
    """/admin/* against a throwaway SQLite DB; `wg` calls are mocked."""

    @classmethod
    def setUpClass(cls):
        if engine.dialect.name != "sqlite":
            raise RuntimeError("Admin API tests must use an isolated SQLite database")
        Base.metadata.create_all(bind=engine)
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        Base.metadata.drop_all(bind=engine)

    def setUp(self):
        self.db = SessionLocal()
        self.server = models.Server(
            name="node-1", country="DE", city="Frankfurt", endpoint="203.0.113.10",
            port=51820, public_key="server-pub", dns="1.1.1.1", current_users=2,
        )
        self.db.add(self.server)
        self.db.commit()
        self.online = models.User(
            username="online1", password_hash="secret-hash", token_hash="t" * 64,
            public_key="pk-online", ip_address="10.10.0.2/32",
            server_id=self.server.id, peer_enabled=True,
        )
        self.asleep = models.User(
            username="asleep1", password_hash="secret-hash",
            public_key="pk-asleep", ip_address="10.10.0.3/32",
            server_id=self.server.id, peer_enabled=True,
        )
        self.db.add_all([self.online, self.asleep])
        self.db.commit()

    def tearDown(self):
        self.db.query(models.User).delete()
        self.db.query(models.Server).delete()
        self.db.commit()
        self.db.close()

    def _live(self):
        return INTERFACE, {
            "pk-online": _peer("pk-online", "10.10.0.2/32", handshake_age=10, rx=1500, tx=9000),
            "pk-asleep": _peer("pk-asleep", "10.10.0.3/32", handshake_age=3600, rx=100, tx=200),
        }

    # --- authorization ---------------------------------------------------------

    def test_every_admin_route_requires_the_admin_key(self):
        uid = self.online.id
        routes = [
            ("get", "/admin/overview"),
            ("get", "/admin/users"),
            ("post", f"/admin/users/{uid}/connect"),
            ("post", f"/admin/users/{uid}/disconnect"),
            ("delete", f"/admin/users/{uid}"),
        ]
        for method, path in routes:
            for headers in ({}, {"X-Provisioning-Key": PROVISIONING_API_KEY}, {"X-Admin-Key": "wrong"}):
                with self.subTest(method=method, path=path, headers=list(headers)):
                    resp = getattr(self.client, method)(path, headers=headers)
                    self.assertEqual(resp.status_code, 401)
                    body = resp.json()
                    self.assertFalse(body["success"])
                    self.assertIsNone(body["data"])
        # Nothing was changed by the rejected calls.
        self.assertEqual(self.db.query(models.User).count(), 2)

    # --- overview ----------------------------------------------------------------

    def test_overview_combines_database_and_live_wireguard(self):
        with patch("app.services.admin_service.read_dump", return_value=self._live()):
            resp = self.client.get("/admin/overview", headers=ADMIN)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["success"])
        data = body["data"]
        self.assertEqual(data["database"], "ok")
        self.assertEqual(data["wireguard"]["status"], "ok")
        self.assertEqual(data["wireguard"]["peers_on_interface"], 2)
        self.assertEqual(data["servers"], {"total": 1, "active": 1})
        self.assertEqual(data["users"], {"total": 2, "peer_enabled": 2, "online": 1})
        self.assertEqual(data["traffic"], {"rx_bytes": 1600, "tx_bytes": 9200})

    def test_overview_reports_wireguard_down_without_failing(self):
        resp = self.client.get("/admin/overview", headers=ADMIN)  # no wg binary here
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["data"]
        self.assertEqual(data["wireguard"]["status"], "unavailable")
        self.assertEqual(data["users"]["online"], 0)

    # --- users -------------------------------------------------------------------

    def test_users_list_joins_live_peer_data_and_hides_secrets(self):
        with patch("app.services.admin_service.read_dump", return_value=self._live()):
            resp = self.client.get("/admin/users", headers=ADMIN)
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("secret-hash", resp.text)
        self.assertNotIn("password_hash", resp.text)
        self.assertNotIn("token_hash", resp.text)

        data = resp.json()["data"]
        self.assertTrue(data["wireguard_available"])
        by_name = {u["username"]: u for u in data["users"]}
        online, asleep = by_name["online1"], by_name["asleep1"]
        self.assertTrue(online["online"])
        self.assertEqual(online["server_name"], "node-1")
        self.assertEqual(online["ip_address"], "10.10.0.2/32")
        self.assertEqual(online["rx_bytes"], 1500)
        self.assertLess(online["handshake_age_seconds"], 60)
        # Asleep: on the interface and still enabled, just not online.
        self.assertFalse(asleep["online"])
        self.assertTrue(asleep["peer_on_interface"])
        self.assertTrue(asleep["peer_enabled"])

    def test_users_list_marks_peer_state_unknown_when_wireguard_is_down(self):
        resp = self.client.get("/admin/users", headers=ADMIN)
        data = resp.json()["data"]
        self.assertFalse(data["wireguard_available"])
        self.assertTrue(all(u["peer_on_interface"] is None for u in data["users"]))

    # --- connect / disconnect ------------------------------------------------------

    def test_admin_connect_and_disconnect_toggle_peer(self):
        uid = self.asleep.id
        with patch("app.services.user_service.disconnect_peer",
                   return_value={"success": True, "data": None, "error": None}) as remove:
            resp = self.client.post(f"/admin/users/{uid}/disconnect", headers=ADMIN)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["data"], {"user_id": uid, "peer_enabled": False, "deleted": False})
        remove.assert_called_once_with("pk-asleep")
        self.db.refresh(self.asleep)
        self.assertFalse(self.asleep.peer_enabled)

        with patch("app.services.user_service.add_peer") as add:
            resp = self.client.post(f"/admin/users/{uid}/connect", headers=ADMIN)
        self.assertEqual(resp.status_code, 200)
        add.assert_called_once_with("pk-asleep", "10.10.0.3/32")
        self.db.refresh(self.asleep)
        self.assertTrue(self.asleep.peer_enabled)

    def test_admin_connect_surfaces_wireguard_failure_as_502(self):
        resp = self.client.post(f"/admin/users/{self.asleep.id}/connect", headers=ADMIN)
        self.assertEqual(resp.status_code, 502)
        self.assertEqual(resp.json()["error"], "Unable to connect VPN peer")

    def test_admin_actions_on_unknown_user_return_404(self):
        for method, path in (("post", "/admin/users/9999/connect"),
                             ("post", "/admin/users/9999/disconnect"),
                             ("delete", "/admin/users/9999")):
            with self.subTest(path=path):
                resp = getattr(self.client, method)(path, headers=ADMIN)
                self.assertEqual(resp.status_code, 404)
                self.assertEqual(resp.json()["error"], "User not found")

    # --- delete ------------------------------------------------------------------

    def test_delete_removes_peer_user_and_frees_server_slot(self):
        uid = self.online.id
        with patch("app.services.admin_service.disconnect_peer",
                   return_value={"success": True, "data": None, "error": None}) as remove:
            resp = self.client.delete(f"/admin/users/{uid}", headers=ADMIN)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["data"], {"user_id": uid, "peer_enabled": None, "deleted": True})
        remove.assert_called_once_with("pk-online")

        self.db.expire_all()
        self.assertIsNone(self.db.get(models.User, uid))
        self.assertEqual(self.db.get(models.Server, self.server.id).current_users, 1)

    def test_delete_is_refused_when_peer_cannot_be_removed_from_live_wg0(self):
        failed = {"success": False, "data": None, "error": "WireGuard command failed"}
        with patch("app.services.admin_service.disconnect_peer", return_value=failed), \
             patch("app.services.admin_service.interface_is_up", return_value=True):
            resp = self.client.delete(f"/admin/users/{self.online.id}", headers=ADMIN)
        self.assertEqual(resp.status_code, 502)
        self.db.expire_all()
        self.assertIsNotNone(self.db.get(models.User, self.online.id))
        self.assertEqual(self.db.get(models.Server, self.server.id).current_users, 2)

    def test_delete_goes_ahead_when_wg0_is_down(self):
        # No wg binary in the test environment: removal fails and the
        # interface is down, so there is no live peer left to protect.
        uid = self.asleep.id
        resp = self.client.delete(f"/admin/users/{uid}", headers=ADMIN)
        self.assertEqual(resp.status_code, 200)
        self.db.expire_all()
        self.assertIsNone(self.db.get(models.User, uid))

    def test_server_slot_never_goes_negative(self):
        self.server.current_users = 0
        self.db.commit()
        with patch("app.services.admin_service.disconnect_peer",
                   return_value={"success": True, "data": None, "error": None}):
            self.client.delete(f"/admin/users/{self.online.id}", headers=ADMIN)
        self.db.expire_all()
        self.assertEqual(self.db.get(models.Server, self.server.id).current_users, 0)


if __name__ == "__main__":
    unittest.main()
