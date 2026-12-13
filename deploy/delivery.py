"""Receive an explicitly selected source archive. Never run or extract its contents."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

URL = "https://github.com/RomanKeter/school-site.git"
CONTROL = "refs/heads/academy/status"
SOURCE = "refs/heads/academy/p0"
POINTER = "docs/academy/DELIVERY.sha"
ROOT = Path("/var/lib/school-delivery")
PATHS = ("apps", "config", "content_samples", "static", "templates", "manage.py", "requirements.txt")
EXTENSIONS = {".py", ".txt", ".json", ".html", ".js", ".css", ".svg", ".woff2",
              ".png", ".jpg", ".jpeg", ".webp", ".avif", ".ico", ".webmanifest"}
MAX_BYTES = 96 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(value):
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{40}", value), "invalid commit")
    return value


def git(work, *args):
    env = {"PATH": "/usr/bin:/bin", "HOME": str(work), "LANG": "C", "GIT_TERMINAL_PROMPT": "0",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_NO_REPLACE_OBJECTS": "1"}
    for key in ("HTTPS_PROXY", "https_proxy", "NO_PROXY", "no_proxy"):
        if key in os.environ:
            env[key] = os.environ[key]
    return subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "fetch.fsckObjects=true",
         "-c", "http.followRedirects=false", *args], env=env, cwd=work,
        check=True, stdout=subprocess.PIPE, timeout=100
    ).stdout


def digest(path):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_BYTES,
            "invalid archive")
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def pack(work, commit):
    rows = git(work, "ls-tree", "-rz", commit, "--", *PATHS)
    files = {}
    for row in rows.rstrip(b"\0").split(b"\0"):
        info, name = row.decode("utf-8").split("\t", 1)
        mode, kind, oid = info.split()
        require(kind == "blob" and mode in ("100644", "100755"), "links and submodules denied")
        require(Path(name).suffix in EXTENSIONS and "\\" not in name
                and all(part and not part.startswith(".") for part in name.split("/")),
                "unexpected source path")
        files[name] = oid
    require({"manage.py", "requirements.txt", "config/settings.py", "config/wsgi.py"} <= files.keys(),
            "incomplete source")
    archive = work / "incoming.tar"
    git(work, "archive", "--format=tar", "--output=incoming.tar", commit, "--", *PATHS)
    checksum = digest(archive)
    with tarfile.open(archive, "r:") as tar:
        for item in tar:
            if item.isdir():
                require(all(s and not s.startswith(".") for s in item.name.split("/")), "unsafe dir")
                continue
            require(item.isfile() and item.name in files and item.size <= MAX_BYTES, "invalid member")
            h = hashlib.sha1(f"blob {item.size}\0".encode(), usedforsecurity=False)
            with tar.extractfile(item) as stream:
                for part in iter(lambda: stream.read(1024 * 1024), b""):
                    h.update(part)
            require(h.hexdigest() == files.pop(item.name), "blob mismatch")
    require(not files, "archive omitted files")
    return archive, checksum


def receive(root):
    root.mkdir(mode=0o700, exist_ok=True)
    require(not root.is_symlink() and root.stat().st_uid == os.geteuid()
            and root.stat().st_mode & 0o077 == 0, "private directory required")
    state = root / "state.json"
    with (root / "lock").open("a") as lock, tempfile.TemporaryDirectory(dir=root) as tmp:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        work = Path(tmp)
        old = json.loads(state.read_text()) if state.exists() else {}
        current = old.get("candidate")
        if current:
            require(digest(root / (sha(current) + ".tar")) == old["sha256"], "stored archive changed")
        head = sha(git(work, "ls-remote", "--exit-code", URL, CONTROL).decode().split()[0])
        if current and old.get("status_head") == head:
            return current
        git(work, "init", "-q", "--bare")
        git(work, "fetch", "-q", "--no-tags", "--depth=1", URL, CONTROL)
        require(git(work, "rev-parse", "FETCH_HEAD").decode().strip() == head, "status moved, retry")
        chosen = sha(git(work, "show", head + ":" + POINTER).decode("ascii").removesuffix("\n"))
        if current != chosen:
            git(work, "fetch", "-q", "--no-tags", URL, SOURCE)
            require(git(work, "cat-file", "-t", chosen) == b"commit\n", "expected commit")
            git(work, "merge-base", "--is-ancestor", chosen, "FETCH_HEAD")
            archive, checksum = pack(work, chosen)
            archive.replace(root / (chosen + ".tar"))
            new = {"candidate": chosen, "previous": current, "sha256": checksum}
        else:
            new = old.copy()
        new["status_head"] = head
        record = work / "record"
        record.write_text(json.dumps(new, sort_keys=True) + "\n")
        record.replace(state)
        for path in root.glob("*.tar"):
            if re.fullmatch("[a-f0-9]{40}", path.stem) and path.stem not in (chosen, new["previous"]):
                path.unlink()
        return chosen


if __name__ == "__main__":
    os.umask(0o077)
    try:
        # StateDirectory may be exposed via a systemd-managed link to /var/lib/private.
        storage = ROOT.resolve(strict=True)
        require(storage in (ROOT, ROOT.parent / "private" / ROOT.name), "unexpected state directory")
        print("DELIVERED", receive(storage), "• сайт не переключён")
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, tarfile.TarError) as error:
        print("DELIVERY FAILED:", error, file=sys.stderr)
        sys.exit(1)
