"""Exercise the shell runners against a fake Docker CLI and real Git archives."""

import hashlib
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
IMAGE = "sha256:" + "2" * 64
LOADED_IMAGE = "sha256:" + "3" * 64
LAYER = "sha256:" + "4" * 64

DOCKER = """
import json, os, signal, sys
from pathlib import Path

args = sys.argv[1:]
scenario = os.environ["SCENARIO"]
image = "sha256:" + "2" * 64
loaded_image = "sha256:" + "3" * 64
layer = "sha256:" + "4" * 64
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
elif args[:2] == ["buildx", "build"]:
    if scenario == "image-build-error":
        sys.exit(22)
    if "--metadata-file" in args:
        Path(args[args.index("--metadata-file") + 1]).write_text(json.dumps({"containerimage.digest": image}))
    else:
        options = dict(field.split("=", 1) for field in args[args.index("--output") + 1].split(","))
        assert options["type"] == "oci" and options["name"].startswith("ring-host/")
        Path(options["dest"]).touch()
    arch = args[args.index("--label") + 1].split("=")[1]
    Path("image-arch").write_text(arch)
elif args[:2] == ["buildx", "create"]:
    driver = args[args.index("--driver-opt") + 1]
    Path("builder-owner").write_text(driver.partition("env.RING_HOST_RUN=")[2])
elif args[:2] == ["container", "ls"]:
    if scenario == "image-builder-list-error":
        sys.exit(21)
    if scenario == "image-builder-existing":
        print("buildx_buildkit_" + str(Path.cwd().parent.name).replace("ring-host.", "ring-host-").lower() + "0")
elif args[:2] == ["volume", "ls"]:
    pass
elif args[:2] == ["container", "inspect"]:
    owner = Path("builder-owner")
    if not owner.exists():
        sys.exit(1)
    print("5" * 64)
    print("RING_HOST_RUN=" + ("foreign" if scenario == "image-builder-race" else owner.read_text()))
elif args[:2] == ["image", "inspect"]:
    ref = args[-1]
    if scenario == "image-inspect-error":
        print("daemon connection lost", file=sys.stderr)
        sys.exit(23)
    if ref not in (image, loaded_image):
        sys.exit(0 if scenario == "image-existing-tag" else 1)
    print(json.dumps([{
        "Id": loaded_image if scenario == "image-id-mismatch" else ref,
        "RepoTags": ["existing/image:retagged"] if scenario == "image-tag-race" else None,
        "Config": {"Labels": {
            "io.hass.arch": Path("image-arch").read_text(),
            "org.opencontainers.image.revision": Path("../revision").read_text().strip(),
        }},
        "RootFS": {"Layers": [layer]},
    }]))
elif args[0] == "load":
    if scenario == "image-import-error":
        print("daemon failed during import", file=sys.stderr)
        sys.exit(24)
    print("Loaded image ID: " + loaded_image)
    if scenario == "image-ambiguous-import":
        print("Loaded image ID: " + image)
elif args[0] == "run":
    if scenario.startswith("image-"):
        if "--cidfile" in args:
            Path(args[args.index("--cidfile") + 1]).write_text("1" * 64)
            print(Path("../revision").read_text(), end="")
        elif "/lib/apk/db/installed" in args:
            if scenario == "image-tag-race":
                print("the verified image disappeared", file=sys.stderr)
                sys.exit(125)
            print("P:fixture")
        elif "--version" in args:
            print("v22.23.5")
        elif "-encoders" in args:
            print("libopus libx264")
        else:
            print("fixture hash")
        sys.exit(0)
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
            ["bash", ROOT / "tests" / script, *args], cwd=ROOT, timeout=60,
            env={**self.env, "SCENARIO": scenario}, capture_output=True, text=True,
        )

    def smoke(self, scenario):
        return self.run_script("image-smoke.sh", scenario, "ring-mqtt", "linux/amd64", "fixture")

    def docker_calls(self):
        return list(map(json.loads, self.calls.read_text().splitlines()))

    def cleanup_commands(self):
        return [
            args for args in self.docker_calls() if args[0] in ("logs", "rm")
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
        candidate_runs = [args for args in self.docker_calls() if args[0] == "run" and args[-1] == "fixture"]
        self.assertEqual(len(candidate_runs), 4)
        for args in candidate_runs:
            self.assertEqual(args[args.index("--pull") + 1], "never")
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

    def source_archive(self, source=None):
        source = source or self.work / "repo"
        source.mkdir(exist_ok=True)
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

    def run_image_host(self, scenario, full=False):
        source = self.work / "repo"
        for app in ("ring-mqtt", "go2rtc-hevc-fix"):
            (source / app).mkdir(parents=True, exist_ok=True)
            (source / app / "config.yaml").write_text('version: "2026.12.1"\n')
        (source / "tests").mkdir()
        (source / "tests/image-smoke.sh").write_text(
            '[[ $3 =~ ^sha256:[0-9a-f]{64}$ ]]\nprintf "%s\\n" "$3" >> "$CALLS.smoke"\n'
        )
        if full:
            config = b"{}"
            summary = {"config": "sha256:" + hashlib.sha256(config).hexdigest(), "diff_ids": [LAYER]}
            (source / "tests/verify-oci.py").write_text(f"print({json.dumps(summary)!r})\n")
            self.stub("skopeo", "#!/usr/bin/env python3\n" + textwrap.dedent(f"""
                import io, json, os, sys, tarfile
                if sys.argv[1] == "--version":
                    sys.exit(0)
                path = sys.argv[-1].removeprefix("docker-archive:")
                tags = ["existing/image:latest"] if os.environ["SCENARIO"] == "image-tagged-import" else []
                with tarfile.open(path, "w") as archive:
                    for name, data in {{"config.json": {config!r},
                                        "manifest.json": json.dumps([{{"Config": "config.json",
                                                                      "RepoTags": tags}}]).encode()}}.items():
                        member = tarfile.TarInfo(name)
                        member.size = len(data)
                        archive.addfile(member, io.BytesIO(data))
            """))
        archive = self.source_archive(source)
        mode = ["--full-matrix"] if full else []
        result = self.run_script("host-images.sh", scenario, "--isolated-host", archive, self.work, *mode)
        calls = self.docker_calls()
        for args in calls:
            self.assertNotIn(args[:2], (
                ["image", "rm"], ["image", "tag"], ["buildx", "rm"], ["volume", "rm"],
            ))
            if args[:2] == ["buildx", "build"]:
                self.assertNotIn("--tag", args)
            if args[:2] == ["image", "inspect"]:
                self.assertIn(args[-1], (IMAGE, LOADED_IMAGE))
        return result, calls

    def test_existing_tag_does_not_affect_amd64_smoke(self):
        result, calls = self.run_image_host("image-existing-tag")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls.with_suffix(".jsonl.smoke").read_text().splitlines(), [IMAGE, IMAGE])
        self.assertEqual(sum(args[:2] == ["buildx", "build"] for args in calls), 2)

    def test_daemon_error_during_image_inspect_aborts(self):
        result, calls = self.run_image_host("image-inspect-error")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(["image", "inspect", IMAGE], calls)
        self.assertFalse(any(IMAGE in args for args in calls if args[0] == "run"))

    def test_amd64_build_error_does_not_inspect_or_remove_any_image(self):
        result, calls = self.run_image_host("image-build-error")
        self.assertEqual(result.returncode, 22)
        self.assertFalse(any(args[:2] == ["image", "inspect"] for args in calls))

    def test_wrong_image_identity_aborts(self):
        result, calls = self.run_image_host("image-id-mismatch")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(IMAGE in args for args in calls if args[0] == "run"))

    def test_concurrent_retag_and_image_loss_never_fall_back_to_a_tag(self):
        result, calls = self.run_image_host("image-tag-race")
        self.assertEqual(result.returncode, 125)
        runtime = [args for args in calls if "/lib/apk/db/installed" in args]
        self.assertEqual(len(runtime), 1)
        self.assertIn(IMAGE, runtime[0])
        self.assertEqual(runtime[0][runtime[0].index("--pull") + 1], "never")

    def test_load_error_cleans_only_the_owned_builder_and_probes(self):
        result, calls = self.run_image_host("image-import-error", full=True)
        self.assertEqual(result.returncode, 24)
        self.assertTrue(any(args[0] == "load" for args in calls))
        self.assertFalse(any(args[:2] == ["image", "inspect"] for args in calls))
        self.assertIn(["container", "rm", "-f", "5" * 64], calls)

    def test_import_rejects_archive_with_existing_tag_before_load(self):
        result, calls = self.run_image_host("image-tagged-import", full=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(args[0] == "load" for args in calls))

    def test_import_rejects_ambiguous_image_ids_before_inspection(self):
        result, calls = self.run_image_host("image-ambiguous-import", full=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(any(args[0] == "load" for args in calls))
        self.assertFalse(any(args[:2] == ["image", "inspect"] for args in calls))

    def test_full_matrix_uses_only_the_reported_untagged_image_id(self):
        result, calls = self.run_image_host("image-full-success", full=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls.with_suffix(".jsonl.smoke").read_text().splitlines(), [LOADED_IMAGE] * 7)
        self.assertEqual(sum(args[0] == "load" for args in calls), 7)

    def test_builder_name_collision_fails_without_use_or_removal(self):
        result, calls = self.run_image_host("image-builder-existing", full=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(args[:2] in (["buildx", "create"], ["container", "rm"]) for args in calls))

    def test_builder_inventory_error_fails_without_use_or_removal(self):
        result, calls = self.run_image_host("image-builder-list-error", full=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(args[:2] in (["buildx", "create"], ["container", "rm"]) for args in calls))

    def test_builder_replacement_before_verification_is_never_used_or_removed(self):
        result, calls = self.run_image_host("image-builder-race", full=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(args[:2] == ["buildx", "build"] for args in calls))
        self.assertNotIn(["container", "rm", "-f", "5" * 64], calls)
