"""All fixtures are synthetic. No launchd, external requests, or real workspace data."""
import contextlib
import io
import json
import os
from pathlib import Path
import plistlib
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import manage
from wechat_dot_bridge.net_transport import NetworkFailure


class ManagementTests(unittest.TestCase):
    def setUp(self):
        self.previous = os.umask(0o077)
        self.addCleanup(os.umask, self.previous)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve() / "test home"
        base = self.home / ".local/share/wechat2dot"
        (base / "tunnel").mkdir(mode=0o700, parents=True)
        (base / ".macos-bridge-v1").touch(mode=0o600)
        (base / "tunnel/tunnel-client").touch(mode=0o700)
        self.b = manage.Bridge(self.home)
        self.run = self.enterContext(patch.object(manage, "run", return_value=Mock(returncode=0)))
        self.loaded = self.enterContext(patch.object(self.b, "loaded", return_value=False))
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.key = "sk-" + "0" * 32
        self.identity = "tunnel_" + "a" * 32
        with patch.object(manage, "hidden", side_effect=[self.identity, self.key]):
            self.b.dispatch("init")

    def data(self, expires=0):
        with contextlib.closing(sqlite3.connect(self.b.state / "bridge.sqlite3")) as db:
            db.executescript("""
                CREATE TABLE binding(enabled, token);
                INSERT INTO binding VALUES(0,'private-data');
                CREATE TABLE subscriptions(status,expires_at);
                CREATE TABLE event_metadata(key,value);
                INSERT INTO event_metadata VALUES('observed_host','sample.openai.com');
            """)
            db.execute("INSERT INTO subscriptions VALUES('active',?)", (expires,))
            db.commit()

    def test_initialization_privacy(self):
        with patch.object(manage, "hidden", side_effect=AssertionError):
            self.b.dispatch("init")
        profile = self.b.profile.read_text()
        self.assertIn(" -I -m wechat2dot ", profile)
        self.assertIn("file:" + str(self.b.key), profile)
        self.assertNotIn(self.key, profile)
        self.assertEqual(0o600, self.b.key.stat().st_mode & 0o777)
        self.assertEqual(0o700, self.b.root.stat().st_mode & 0o777)
        self.assertEqual(self.b.key.read_text(), self.key)
        self.assertNotIn(self.key, self.output.getvalue())

    def test_reject_admin_keys_and_bad_arguments(self):
        with patch.object(manage, "hidden", return_value="sk-admin-" + "x" * 40):
            with self.assertRaises(manage.Problem):
                manage.new_key()
        with contextlib.redirect_stderr(io.StringIO()) as out:
            self.assertEqual(manage.main(["init", self.key]), 2)
        self.assertNotIn(self.key, out.getvalue())

    def test_login_does_not_echo_verification_or_qr(self):
        # Fake the network boundary. The QR is generated in memory only.
        steps = [{"status": "need_verifycode", "requires_phone_verification": True},
                 {"status": "confirmed", "bound": True}]
        display = io.StringIO()
        display.isatty = lambda: True
        with (patch("wechat_dot_bridge.login.start_login", return_value={"status": "wait"}),
              patch("wechat_dot_bridge.login._read_state", return_value={"qrcode_img_content": "private-qr"}),
              patch("wechat_dot_bridge.login.poll_login", side_effect=steps) as poll,
              patch.object(manage, "hidden", return_value="123456"),
              patch.object(manage.time, "sleep"),
              patch.object(sys.stdin, "isatty", return_value=True),
              contextlib.redirect_stderr(display)):
            self.b.dispatch("login")
        self.assertEqual(poll.call_args.kwargs["verify_code"], "123456")
        self.assertNotIn("123456", display.getvalue())
        self.assertNotIn("private-qr", display.getvalue())
        self.assertTrue(display.getvalue().endswith("\033[?1049l"))

    def test_private_files(self):
        self.b.cfg.chmod(0o644)
        with self.assertRaises(ValueError):
            self.b.config()
        self.b.cfg.unlink()
        self.b.cfg.symlink_to(self.b.key)
        with self.assertRaises(ValueError):
            self.b.config()

    def test_status_redacts_details_and_expires(self):
        self.data(1)
        self.b.dispatch("status")
        self.assertNotIn("private-data", self.output.getvalue())
        self.assertNotIn(self.identity, self.output.getvalue())
        self.assertNotIn(str(self.home), self.output.getvalue())
        self.assertEqual(self.b.status()["active_subscriptions"], 0)
        self.assertTrue(self.b.status()["bound"])
        self.assertFalse(self.b.status()["enabled"])

    def test_observed_callback_and_consent_required(self):
        self.data()
        for value in ("sample.openai.com.evil.org", "example.com", "other.openai.com", "127.0.0.1", "*"):
            with self.assertRaises(manage.Problem):
                self.b.dispatch("allow-callback", value)
        with self.assertRaises(manage.Problem):
            self.b.dispatch("resume")
        with patch.object(manage, "confirm") as ask:
            self.b.dispatch("allow-callback", "sample.openai.com")
            self.b.dispatch("resume")
            self.assertEqual(ask.call_count, 2)
            self.assertIn("--confirm-single-consumer", self.run.call_args.args)
            self.assertTrue(self.b.status()["callback_approved"])

    def test_proxy(self):
        with self.assertRaises(NetworkFailure):
            self.b.dispatch("proxy", "http://example.com:9000")
        self.b.dispatch("proxy", "http://127.0.0.1:1234")
        self.assertIn("--control-plane.http-proxy", self.b.settings()["ProgramArguments"])
        self.b.dispatch("proxy", "off")
        self.assertNotIn("--control-plane.http-proxy", self.b.settings()["ProgramArguments"])
        with self.assertRaises(manage.Problem):
            self.b.dispatch("callback-dns", "custom")

    def test_login_agent_lifecycle(self):
        self.data()
        self.b.dispatch("start")
        data = plistlib.loads(self.b.plist.read_bytes())
        self.assertTrue(data["KeepAlive"])
        self.assertEqual(data["Label"], manage.LABEL)
        self.assertNotIn(self.key, str(data))
        with self.assertRaises(manage.Problem):
            self.b.dispatch("pause")
        self.b.dispatch("stop")
        self.assertFalse(self.b.plist.exists())
        self.assertTrue(self.b.cfg.exists())

    def test_reject_unrelated_launch_agent(self):
        self.b.plist.parent.mkdir(parents=True)
        self.b.plist.write_bytes(plistlib.dumps({"Label": "unrelated"}))
        with self.assertRaises(manage.Problem):
            self.b.dispatch("stop")
        self.assertTrue(self.b.plist.exists())

    def rotate(self, works):
        self.loaded.return_value = True
        self.enterContext(patch.object(self.b, "own_plist", return_value=True))
        self.enterContext(patch.object(self.b, "stop"))
        self.enterContext(patch.object(self.b, "start"))
        self.enterContext(patch.object(self.b, "ready", return_value=works))
        self.enterContext(patch.object(manage.time, "sleep"))
        self.enterContext(patch.object(manage, "new_key", return_value="new"))
        self.b.dispatch("rotate-key")

    def test_rotation_rollback(self):
        with self.assertRaises(manage.Problem):
            self.rotate(False)
        self.assertEqual(self.key, self.b.key.read_text())
        self.assertEqual(self.b.start.call_count, 2)
        self.assertFalse(list(self.b.root.glob("rotation.*")))

    def test_rotation_success(self):
        self.rotate(True)
        self.assertEqual("new", self.b.key.read_text())
        self.assertFalse(list(self.b.root.glob("rotation.*")))


if __name__ == "__main__":
    unittest.main()
