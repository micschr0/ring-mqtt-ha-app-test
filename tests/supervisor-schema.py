"""Verify app manifests without launching Supervisor.

Run with the Supervisor 2026.12.0 tree on PYTHONPATH and its pinned Python
requirements installed. Pass the app repository path as the sole argument.
"""

import ast
from pathlib import Path
import re
import subprocess
import sys
from types import ModuleType, SimpleNamespace

from supervisor import const
from supervisor.docker.const import Capabilities
from supervisor.store.validate import SCHEMA_REPOSITORY_CONFIG
from supervisor.validate import docker_image
from awesomeversion import AwesomeVersion
from voluptuous import Invalid
import yaml

BASELINE = "322340967d7c06dd8234ef522a795422fcc3e195"
OCI_PLATFORMS = {
    "amd64": "linux/amd64",
    "aarch64": "linux/arm64",
    "armhf": "linux/arm/v6",
    "armv7": "linux/arm/v7",
}
app_root = Path(sys.argv[1])
supervisor_apps = Path(const.__file__).parent / "apps"


def load_symbol(file, name, namespace):
    source = supervisor_apps / file
    for node in ast.parse(source.read_text()).body:
        if isinstance(node, ast.Assign):
            names = [target.id for target in node.targets if isinstance(target, ast.Name)]
        else:
            names = [getattr(node, "name", None)]
        if name in names:
            subtree = ast.Module(body=[node], type_ignores=[])
            exec(compile(subtree, str(source), "exec"), namespace)
            return namespace[name]
    raise ValueError(f"{name} missing from {source}")


# Use the actual validator without constructing its runtime option-rendering service.
options = ModuleType("supervisor.apps.options")
options.RE_SCHEMA_ELEMENT = load_symbol("options.py", "RE_SCHEMA_ELEMENT", {"re": re})
sys.modules[options.__name__] = options
from supervisor.apps.validate import SCHEMA_APP_CONFIG

rating = load_symbol(
    "utils.py", "rating_security", {**vars(const), "Capabilities": Capabilities, "AppModel": object}
)
SCHEMA_REPOSITORY_CONFIG(yaml.safe_load((app_root / "repository.yaml").read_text()))
workflow = yaml.safe_load((app_root / ".github/workflows/check.yml").read_text())
matrix = workflow["jobs"]["images"]["strategy"]["matrix"]["include"]
actual = {(row["app"], row["arch"], row["platform"]) for row in matrix}
assert len(matrix) == len(actual), "Duplicate image job in CI"
expected = set()
slugs = set()
for app_name, score in (("ring-mqtt", 7), ("go2rtc-hevc-fix", 6)):
    path = f"{app_name}/config.yaml"
    baseline = subprocess.check_output(
        ["git", "show", f"{BASELINE}:{path}"], cwd=app_root, text=True
    )
    baseline_config = SCHEMA_APP_CONFIG(yaml.safe_load(baseline))
    candidate_config = SCHEMA_APP_CONFIG(yaml.safe_load((app_root / path).read_text()))
    for state, config in (("baseline", baseline_config), ("test", candidate_config)):
        if state == "test":
            assert config["slug"] not in slugs
            assert config["slug"].endswith("_test")
            slugs.add(config["slug"])
            assert set(config["arch"]) == set(baseline_config["arch"]), f"Architecture drift in {path}"
            expected.update((app_name, arch, OCI_PLATFORMS[arch]) for arch in config["arch"])
            dockerfile = (app_root / app_name / "Dockerfile").read_text()
            assert re.search(rf"^ARG BUILD_VERSION={re.escape(config['version'])}$", dockerfile, re.M)
        app = SimpleNamespace(
            data=config,
            apparmor=const.SECURITY_DEFAULT,
            with_ingress=config["ingress"],
            host_network=config["host_network"],
            access_auth_api=config["auth_api"],
            signed=False,
            privileged=config.get("privileged", []),
            with_kernel_modules=config["kernel_modules"],
            hassio_role=config["hassio_role"],
            host_pid=config["host_pid"],
            host_uts=config["host_uts"],
            access_docker_api=config["docker_api"],
            with_full_access=config["full_access"],
        )
        assert rating(app) == score
        print(state, config["slug"], config["version"], config["arch"], config["map"], score)

assert actual == expected, f"CI platform drift: missing {expected - actual}; extra {actual - expected}"
versions = list(map(AwesomeVersion, ["2026.12.1", "2026.12.2", "2026.12.10", "2027.1.1"]))
assert all(left < right for left, right in zip(versions, versions[1:]))
print(f"{len(matrix)} CI image jobs match the Supervisor manifests; CalVer ordering verified")

for image in ("tsightler/ring-mqtt:5.9.3", "tsightler/ring-mqtt@sha256:" + "0" * 64):
    try:
        docker_image(image)
    except Invalid:
        continue
    raise AssertionError("Supervisor unexpectedly accepted a tag or digest in the image field")
