"""Exercise the shell runners against a fake Docker CLI and real Git archives."""

import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import textwrap
import unittest


ROOT = Path(__file__).resolve().parents[1]
NETWORK = "a" * 64
SUPERVISOR = "b" * 64
CANDIDATE = "c" * 64
DEV = "d" * 64
BAD_MQTT = "e" * 64
NO_TOKEN = "f" * 64
PROBE = "1" * 64

DOCKER = """
import json, os, signal, sys
from pathlib import Path

args = sys.argv[1:]
scenario = os.environ["SCENARIO"]
with Path(os.environ["CALLS"]).open("a") as log:
    print(json.dumps(args), file=log)
if args[:2] == ["network", "create"]:
    if scenario == "network-conflict":
        print("network already exists", file=sys.stderr)
        sys.exit(1)
    print("a" * 64)
elif args[:2] == ["context", "inspect"]:
    print("unix:///var/run/docker.sock")
elif args[0] == "info":
    print(os.environ["TMPDIR"] if "DockerRootDir" in args[2] else "fixture daemon 6.8 linux/x86_64")
elif args[:2] == ["container", "inspect"]:
    sys.exit(1)
elif args[0] == "run":
    if scenario in ("host", "host-created"):
        if scenario == "host-created":
            Path(args[args.index("--cidfile") + 1]).write_text("1" * 64)
        sys.exit(125)
    if "--cidfile" in args:
        cid = Path(args[args.index("--cidfile") + 1])
        role = cid.stem
    else:
        cid = None
        role = "supervisor" if "/usr/local/bin/node" in args else "candidate"
    if role == "candidate" and scenario == "container-conflict":
        print("container name is already in use", file=sys.stderr)
        sys.exit(125)
    identifier = {
        "supervisor": "b", "candidate": "c", "dev": "d", "bad-mqtt": "e", "no-token": "f",
    }[role] * 64
    if cid is not None:
        cid.write_text(identifier)
    if role == "candidate" and scenario in ("start-failure", "signal"):
        if scenario == "signal":
            os.kill(os.getppid(), signal.SIGTERM)
        print("c" * 64)
        sys.exit(125)
    if role == "no-token":
        print("Missing Supervisor token")
        sys.exit(1)
    if role == "bad-mqtt":
        if scenario == "timeout":
            sys.exit(124)
        print("Invalid app options or private state.")
        sys.exit(1)
    print(identifier)
elif args[0] == "exec":
    if args[-1].endswith("/info"):
        print('{"data":{"supervisor":"2026.12.0"}}')
    elif args[-1].endswith("/get-state"):
        if "-S" in args:
            print("  HTTP/1.1 403 Forbidden", file=sys.stderr)
            sys.exit(1)
        print('{"connected":false}')
    elif "stat" in args:
        print("700" if args[-1] == "/tmp/.bashio" else "600")
elif args == ["logs", "d" * 64]:
    print("Starting Ring-MQTT dev (593a650) with ringstream.")
"""


class HostSmoke(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.calls = self.work / "calls.jsonl"
        self.calls.touch()
        self.env = {
            **os.environ,
            "PATH": f"{self.work}:{os.environ['PATH']}",
            "TMPDIR": str(self.work),
            "CALLS": str(self.calls),
            "DOCKER_HOST": "",
            "DOCKER_CONTEXT": "default",
        }
        self.stub("docker", "#!/usr/bin/env python3\n" + textwrap.dedent(DOCKER))
        self.stub("ss", "#!/bin/sh\nexit 0\n")
        self.stub("ip", "#!/bin/sh\nprintf '[]\\n'\n")

    def stub(self, name, content):
        path = self.work / name
        path.write_text(content)
        path.chmod(0o700)

    def run_script(self, script, scenario, *args):
        return subprocess.run(
            ["bash", ROOT / "tests" / script, *args], cwd=ROOT, timeout=15,
            env={**self.env, "SCENARIO": scenario}, capture_output=True, text=True,
        )

    def smoke(self, scenario):
        return self.run_script("image-smoke.sh", scenario, "ring-mqtt", "linux/amd64", "fixture")

    def cleanup_commands(self):
        calls = map(json.loads, self.calls.read_text().splitlines())
        return [
            args for args in calls if args[0] in ("logs", "rm")
            or args[:2] in (["network", "rm"], ["container", "rm"])
        ]

    def test_network_name_conflict_does_not_read_or_remove_any_resources(self):
        self.assertNotEqual(self.smoke("network-conflict").returncode, 0)
        self.assertEqual(self.cleanup_commands(), [])

    def test_container_name_conflict_leaves_preexisting_container_untouched(self):
        self.assertEqual(self.smoke("container-conflict").returncode, 125)
        self.assertEqual(self.cleanup_commands(), [
            ["logs", SUPERVISOR], ["rm", "-f", SUPERVISOR], ["network", "rm", NETWORK],
        ])

    def test_start_failure_and_term_clean_up_captured_ids(self):
        for scenario, status in (("start-failure", 125), ("signal", 143)):
            with self.subTest(scenario=scenario):
                self.calls.write_text("")
                self.assertEqual(self.smoke(scenario).returncode, status)
                self.assertEqual(self.cleanup_commands(), [
                    ["logs", SUPERVISOR], ["rm", "-f", SUPERVISOR],
                    ["logs", CANDIDATE], ["rm", "-f", CANDIDATE],
                    ["network", "rm", NETWORK],
                ])

    def test_success_and_timeout_own_the_attached_containers_by_id(self):
        result = self.smoke("success")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.cleanup_commands(), [
            ["logs", DEV], ["rm", "-f", SUPERVISOR], ["rm", "-f", CANDIDATE],
            ["rm", "-f", DEV], ["rm", "-f", BAD_MQTT], ["rm", "-f", NO_TOKEN],
            ["network", "rm", NETWORK],
        ])
        self.calls.write_text("")
        result = self.smoke("timeout")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.cleanup_commands(), [
            ["logs", SUPERVISOR], ["rm", "-f", SUPERVISOR],
            ["logs", CANDIDATE], ["rm", "-f", CANDIDATE],
            ["logs", BAD_MQTT], ["rm", "-f", BAD_MQTT], ["network", "rm", NETWORK],
        ])

    def source_archive(self):
        source = self.work / "repo"
        source.mkdir()
        subprocess.run(["git", "init", "-q", source], check=True)
        (source / "source.js").write_text("fixture\n")
        executable = source / "entrypoint.sh"
        executable.write_text("#!/bin/sh\nexit 0\n")
        executable.chmod(0o755)
        git = ["git", "-C", source]
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run(
            [*git, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
             "-c", "commit.gpgsign=false", "commit", "-qm", "Fixture"], check=True,
        )
        archive = self.work / "fixture.tar"
        with archive.open("wb") as file:
            subprocess.run([*git, "-c", "tar.umask=002", "archive", "HEAD"], stdout=file, check=True)
        return archive

    @unittest.skipIf(os.geteuid() == 0, "GNU tar already preserves modes for root")
    def test_host_extracts_git_modes_under_private_output_directory(self):
        archive = self.source_archive()
        result = self.run_script("host-images.sh", "host", "--isolated-host", archive, self.work)
        self.assertEqual(result.returncode, 125, result.stderr)
        [evidence] = self.work.glob("ring-host.*")
        self.assertEqual(stat.S_IMODE(evidence.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((evidence / "revision").stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((evidence / "source/source.js").stat().st_mode), 0o664)
        self.assertEqual(stat.S_IMODE((evidence / "source/entrypoint.sh").stat().st_mode), 0o775)
        self.assertEqual(self.cleanup_commands(), [])

    def test_host_probe_start_failure_removes_only_captured_id(self):
        archive = self.source_archive()
        result = self.run_script("host-images.sh", "host-created", "--isolated-host", archive, self.work)
        self.assertEqual(result.returncode, 125, result.stderr)
        self.assertEqual(self.cleanup_commands(), [["container", "rm", "-f", PROBE]])
