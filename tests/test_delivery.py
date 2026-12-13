"""Integration tests with real Git objects, a synthetic remote and no access to the site."""
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
from unittest import TestCase, mock

from deploy import delivery as d


class TestDelivery(TestCase):
    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Tests", "-c",
                                        "user.email=tests@example.invalid", *args],
                                       cwd=self.repo).decode().strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "test")
        return self.git("rev-parse", "HEAD")

    def select(self, text):
        self.git("switch", "-q", "academy/status")
        (self.repo / d.POINTER).write_text(text + "\n")
        return self.commit()

    def update(self, text):
        self.git("switch", "-q", "academy/p0")
        (self.repo / "requirements.txt").write_text(text)
        return self.commit()

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name) / "remote"
        self.root = Path(directory.name) / "private"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "academy/p0")
        for file in ("manage.py", "config/wsgi.py", "config/settings.py", "requirements.txt",
                     "static/site.js", "apps/example.py", "templates/index.html", "content_samples/a.json",
                     "media/sample.jpg", "db.sqlite3", ".env", "deploy/deploy.sh", "android/app.apk"):
            path = self.repo / file
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text("raise RuntimeError('never run this')\n")
        self.first = self.commit()
        self.git("switch", "-qc", "academy/status")
        (self.repo / d.POINTER).parent.mkdir(parents=True)
        self.select(self.first)
        patcher = mock.patch.object(d, "URL", self.repo.as_uri())
        patcher.start()
        self.addCleanup(patcher.stop)

    def state(self):
        return json.loads((self.root / "state.json").read_text())

    def test_receive_and_repeat(self):
        self.assertEqual(d.receive(self.root), self.first)
        archive = self.root / (self.first + ".tar")
        stamp = archive.stat().st_mtime_ns
        with tarfile.open(archive) as tar:
            self.assertEqual({i.name for i in tar if i.isfile()}, {
                "manage.py", "config/wsgi.py", "config/settings.py", "requirements.txt", "static/site.js",
                "apps/example.py", "templates/index.html", "content_samples/a.json"})
        self.assertEqual(d.digest(archive), self.state()["sha256"])
        self.update("revision without explicit delivery")
        self.assertEqual(d.receive(self.root), self.first)
        self.assertEqual(archive.stat().st_mtime_ns, stamp)

    def test_rollback_and_rotation(self):
        d.receive(self.root)
        two = self.update("two")
        self.select(two)
        self.assertEqual(d.receive(self.root), two)
        self.assertEqual(self.state()["previous"], self.first)
        self.select(self.first)
        self.assertEqual(d.receive(self.root), self.first)
        self.assertEqual(self.state()["previous"], two)
        third = self.update("three")
        self.select(third)
        self.assertEqual(d.receive(self.root), third)
        self.assertEqual({f.stem for f in self.root.glob("*.tar")}, {third, self.first})

    def test_unknown_or_injected_selector(self):
        d.receive(self.root)
        before = self.state()
        for value in ("main", self.first + "\n--help", "../", "a" * 40, ""):
            with self.subTest(value=value):
                self.select(value)
                with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                    d.receive(self.root)
                self.assertEqual(before, self.state())

    def test_reject_status_commit(self):
        d.receive(self.root)
        prior = self.state()
        self.select(prior["status_head"])
        with self.assertRaises(subprocess.CalledProcessError):
            d.receive(self.root)
        self.assertEqual(self.state(), prior)

    def test_symlinks_and_hidden_files(self):
        d.receive(self.root)
        for file in ("apps/link.py", "config/.private.json", "static/secret.key"):
            self.git("switch", "-q", "academy/p0")
            path = self.repo / file
            if file.endswith("link.py"):
                path.symlink_to("../manage.py")
            else:
                path.write_text("test")
            self.select(self.commit())
            with self.assertRaises(ValueError):
                d.receive(self.root)
            self.assertEqual(self.state()["candidate"], self.first)
            self.git("switch", "-q", "academy/p0")
            path.unlink()
            self.commit()

    def test_network_failure(self):
        d.receive(self.root)
        prior = self.state()
        with mock.patch.object(d, "URL", (self.repo / "nonexistent").as_uri()):
            with self.assertRaises(subprocess.CalledProcessError):
                d.receive(self.root)
        self.assertEqual(self.state(), prior)
        self.assertEqual(d.digest(self.root / (self.first + ".tar")), prior["sha256"])

    def test_only_network_proxy_is_forwarded(self):
        with mock.patch.dict(d.os.environ, {"HTTPS_PROXY": "https://proxy.invalid",
                                             "GIT_SSL_NO_VERIFY": "true", "POSTGRES_DB": "ignored"}):
            with mock.patch.object(d.subprocess, "run") as run:
                d.git(self.repo, "version")
        env = run.call_args.kwargs["env"]
        self.assertEqual(env["HTTPS_PROXY"], "https://proxy.invalid")
        self.assertNotIn("GIT_SSL_NO_VERIFY", env)
        self.assertNotIn("POSTGRES_DB", env)

    def test_corruption(self):
        d.receive(self.root)
        (self.root / (self.first + ".tar")).write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "changed"):
            d.receive(self.root)

    def test_locked_or_shared(self):
        self.root.mkdir(mode=0o700)
        with (self.root / "lock").open("a") as lock:
            d.fcntl.flock(lock, d.fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):
                d.receive(self.root)
        self.root.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "private"):
            d.receive(self.root)
