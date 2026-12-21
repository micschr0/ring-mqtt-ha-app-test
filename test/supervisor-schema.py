#!/usr/bin/env python3
"""Validate Ring-MQTT manifests against the Supervisor 2026.12.0 schema.

This is a minimal standalone adaptation of the Home Assistant Supervisor
2026.12.0 schema code (Apache-2.0, see LICENSES/Apache-2.0.txt), pinned to tag
2026.12.0 / commit 8ee64eb99ba042c58a0321e11d3af9f88bce7599:

- supervisor/apps/validate.py (blob 7c40bd12bccbf620f21eed2eb1ec13b1478d4814)
- supervisor/apps/options.py
- supervisor/store/validate.py
- supervisor/validate.py
- supervisor/docker/utils.py

It checks ring-mqtt/config.yaml against SCHEMA_APP_CONFIG and repository.yaml
against SCHEMA_REPOSITORY_CONFIG, rejects manifest keys that Supervisor would
silently drop, keeps the manifest version in sync with the Dockerfile, and
checks the Supervisor security rating used by the app.
"""

import copy
from enum import StrEnum
from pathlib import Path
import re
import sys
from types import SimpleNamespace

from awesomeversion import AwesomeVersion
import voluptuous as vol
import yaml

SUPERVISOR_VERSION = "2026.12.0"
SUPERVISOR_COMMIT = "8ee64eb99ba042c58a0321e11d3af9f88bce7599"

ARCH_ALL_COMPAT = ["aarch64", "amd64", "armhf", "armv7", "i386"]
MACHINE_DEPRECATED = [
    "odroid-xu",
    "qemuarm",
    "qemux86",
    "raspberrypi",
    "raspberrypi2",
    "raspberrypi3",
    "raspberrypi4",
    "tinker",
]
ROLE_DEFAULT = "default"
ROLE_MANAGER = "manager"
ROLE_ADMIN = "admin"
ROLE_ALL = [ROLE_DEFAULT, "homeassistant", "backup", ROLE_MANAGER, ROLE_ADMIN]
SECURITY_PROFILE = "profile"
SECURITY_DEFAULT = "default"
SECURITY_DISABLE = "disable"
INGRESS_DYNAMIC_PORT_MIN = 62000
INGRESS_DYNAMIC_PORT_MAX = 65500

RE_SLUG = r"[-_.A-Za-z0-9]+"
RE_SLUG_FIELD = re.compile(r"^" + RE_SLUG + r"$")
RE_VOLUME = re.compile(
    r"^(data|config|ssl|local_apps|addons|backup|share|media|homeassistant_config|"
    r"all_app_configs|all_addon_configs|app_config|addon_config)(?::(rw|ro))?$"
)
RE_SERVICE = re.compile(r"^(?P<service>mqtt|mysql):(?P<rights>provide|want|need)$")
RE_DOCKER_IMAGE_BUILD = re.compile(
    r"^([a-zA-Z\-\.:\d{}]+/)*?([\-\w{}]+)/([\-\w{}]+)(:[\.\-\w{}]+)?$"
)
RE_MACHINE = re.compile(
    r"^!?(?:"
    r"|intel-nuc"
    r"|khadas-vim3"
    r"|generic-aarch64"
    r"|generic-x86-64"
    r"|odroid-c2"
    r"|odroid-c4"
    r"|odroid-m1"
    r"|odroid-n2"
    r"|odroid-xu"
    r"|qemuarm-64"
    r"|qemuarm"
    r"|qemux86-64"
    r"|qemux86"
    r"|raspberrypi"
    r"|raspberrypi2"
    r"|raspberrypi3-64"
    r"|raspberrypi3"
    r"|raspberrypi4-64"
    r"|raspberrypi4"
    r"|raspberrypi5-64"
    r"|yellow"
    r"|green"
    r"|tinker"
    r")$"
)

RE_SCHEMA_ELEMENT = re.compile(
    r"^(?:"
    r"|bool"
    r"|email"
    r"|url"
    r"|port"
    r"|device(?:\((?P<filter>subsystem=[a-z]+)\))?"
    r"|str(?:\((?P<s_min>\d+)?,(?P<s_max>\d+)?\))?"
    r"|password(?:\((?P<p_min>\d+)?,(?P<p_max>\d+)?\))?"
    r"|int(?:\((?P<i_min>-?\d+)?,(?P<i_max>-?\d+)?\))?"
    r"|float(?:\((?P<f_min>-?\d*\.?\d+)?,(?P<f_max>-?\d*\.?\d+)?\))?"
    r"|match\((?P<match>.*)\)"
    r"|list\((?P<list>.+)\)"
    r")\??$"
)

SCHEMA_ELEMENT = vol.Schema(
    vol.Any(
        vol.Match(RE_SCHEMA_ELEMENT),
        [
            vol.Any(
                vol.Match(RE_SCHEMA_ELEMENT),
                {str: vol.Self},
            )
        ],
        {str: vol.Self},
    )
)


class AppBackupMode(StrEnum):
    HOT = "hot"
    COLD = "cold"


class MappingType(StrEnum):
    DATA = "data"
    CONFIG = "config"
    SSL = "ssl"
    LOCAL_APPS = "local_apps"
    BACKUP = "backup"
    SHARE = "share"
    MEDIA = "media"
    HOMEASSISTANT_CONFIG = "homeassistant_config"
    ALL_APP_CONFIGS = "all_app_configs"
    APP_CONFIG = "app_config"
    ADDONS = "addons"
    ALL_ADDON_CONFIGS = "all_addon_configs"
    ADDON_CONFIG = "addon_config"


class AppBootConfig(StrEnum):
    AUTO = "auto"
    MANUAL = "manual"
    MANUAL_ONLY = "manual_only"


class AppStartup(StrEnum):
    INITIALIZE = "initialize"
    SYSTEM = "system"
    SERVICES = "services"
    APPLICATION = "application"
    ONCE = "once"


class AppStage(StrEnum):
    STABLE = "stable"
    EXPERIMENTAL = "experimental"
    DEPRECATED = "deprecated"


class LogFormatter(StrEnum):
    PLAIN = "plain"
    TIMESTAMP = "timestamp"
    VERBOSE = "verbose"


class Capabilities(StrEnum):
    AUDIT_WRITE = "AUDIT_WRITE"
    BPF = "BPF"
    CHECKPOINT_RESTORE = "CHECKPOINT_RESTORE"
    DAC_READ_SEARCH = "DAC_READ_SEARCH"
    IPC_LOCK = "IPC_LOCK"
    MKNOD = "MKNOD"
    NET_ADMIN = "NET_ADMIN"
    NET_RAW = "NET_RAW"
    PERFMON = "PERFMON"
    SETFCAP = "SETFCAP"
    SYS_ADMIN = "SYS_ADMIN"
    SYS_MODULE = "SYS_MODULE"
    SYS_NICE = "SYS_NICE"
    SYS_PTRACE = "SYS_PTRACE"
    SYS_RAWIO = "SYS_RAWIO"
    SYS_RESOURCE = "SYS_RESOURCE"
    SYS_TIME = "SYS_TIME"


DOMAIN_NAME_COMPONENT = r"(?:[a-zA-Z0-9]|[a-zA-Z0-9][a-zA-Z0-9-]*[a-zA-Z0-9])"
IMAGE_DOMAIN_REGEX = re.compile(
    rf"(?:{DOMAIN_NAME_COMPONENT}(?:\.{DOMAIN_NAME_COMPONENT})*|"
    r"\[(?:[a-fA-F0-9:]+)\])"
    r"(?::[0-9]+)?"
)
RE_IMAGE_ALPHANUMERIC = r"(?:[a-z0-9]|\{[a-z]+\})+"
RE_IMAGE_SEPARATOR = r"(?:[._]|__|-+)"
RE_IMAGE_PATH_COMPONENT = re.compile(
    rf"^{RE_IMAGE_ALPHANUMERIC}(?:{RE_IMAGE_SEPARATOR}{RE_IMAGE_ALPHANUMERIC})*$"
)

network_port = vol.All(vol.Coerce(int), vol.Range(min=1, max=65535))
docker_port = vol.All(str, vol.Match(r"^\d+(?:/tcp|/udp)?$"))
docker_ports = vol.Schema({docker_port: vol.Maybe(network_port)})
docker_ports_description = vol.Schema({docker_port: str})


def version_tag(value):
    if value is None:
        return None
    if isinstance(value, AwesomeVersion):
        return value
    return AwesomeVersion(value)


def split_docker_domain(image_ref):
    maybe_domain, separator, maybe_remainder = image_ref.partition("/")
    if not separator:
        return None, image_ref
    if maybe_domain == "index.docker.io":
        return "docker.io", maybe_remainder
    if (
        maybe_domain == "localhost"
        or "." in maybe_domain
        or ":" in maybe_domain
        or maybe_domain.lower() != maybe_domain
    ):
        return maybe_domain, maybe_remainder
    return None, image_ref


def is_registry_domain(domain):
    return IMAGE_DOMAIN_REGEX.fullmatch(domain) is not None


def docker_image(image):
    if not image or not isinstance(image, str):
        raise vol.Invalid(f"Expected a non-empty string for docker image, got: {image}")
    registry, path = split_docker_domain(image)
    if registry:
        if registry != registry.lower():
            raise vol.Invalid(f"Docker image registry must be lowercase: {image}")
        if not is_registry_domain(registry):
            raise vol.Invalid(f"Invalid Docker image registry '{registry}' in: {image}")
    if not path:
        raise vol.Invalid(f"Docker image has no name: {image}")
    if ":" in path:
        raise vol.Invalid(f"Docker image must not contain a tag: {image}")
    for component in path.split("/"):
        if not RE_IMAGE_PATH_COMPONENT.match(component):
            raise vol.Invalid(
                f"Invalid Docker image path component '{component}' in: {image}"
            )
    return image


def _warn_app_config(log):
    def _warn(config):
        name = config.get("name")
        if not name:
            raise vol.Invalid("Invalid app config!")
        if "advanced" in config:
            log(
                "App '%s' uses the deprecated 'advanced' config field, which is ignored.",
                name,
            )
        if config.get("full_access", False) and (
            config.get("devices") or config.get("uart") or config.get("usb") or config.get("gpio")
        ):
            log(
                "App '%s' has full device access; its selective device access configuration is redundant and ignored.",
                name,
            )
        if config.get("backup", AppBackupMode.HOT) == AppBackupMode.COLD and (
            config.get("backup_post") or config.get("backup_pre")
        ):
            log(
                "App '%s' only supports COLD backups but configures pre/post backup commands, which are ignored.",
                name,
            )
        if deprecated_arches := [
            arch for arch in config.get("arch", []) if arch in ["armhf", "armv7", "i386"]
        ]:
            log("App '%s' uses deprecated 'arch' values: %s", name, deprecated_arches)
        if deprecated_machines := [
            machine
            for machine in config.get("machine", [])
            if machine.lstrip("!") in MACHINE_DEPRECATED
        ]:
            log(
                "App '%s' uses deprecated 'machine' values: %s",
                name,
                deprecated_machines,
            )
        if "codenotary" in config:
            log(
                "App '%s' uses the deprecated 'codenotary' config field, which is no longer used and ignored.",
                name,
            )
        legacy_map_types = {
            MappingType.ADDONS: MappingType.LOCAL_APPS,
            MappingType.ALL_ADDON_CONFIGS: MappingType.ALL_APP_CONFIGS,
            MappingType.ADDON_CONFIG: MappingType.APP_CONFIG,
        }
        for volume in config["map"]:
            if (volume_type := volume["type"]) in legacy_map_types:
                log(
                    "App '%s' uses legacy map type '%s'; use '%s' instead.",
                    name,
                    volume_type,
                    legacy_map_types[volume_type],
                )
        if config.get("ingress") and config.get("ingress_port") == 0:
            for container_port in config.get("ports", {}):
                port_number = str(container_port).partition("/")[0]
                if (
                    port_number.isdigit()
                    and INGRESS_DYNAMIC_PORT_MIN <= int(port_number) <= INGRESS_DYNAMIC_PORT_MAX
                ):
                    raise vol.Invalid(
                        f"App '{name}' uses dynamic ingress port selection (ingress_port: 0) "
                        f"but maps port {port_number} which is reserved for dynamic ingress "
                        f"ports ({INGRESS_DYNAMIC_PORT_MIN}-{INGRESS_DYNAMIC_PORT_MAX}). "
                        "Please report this to the maintainer of the app."
                    )
        return config

    return _warn


def _migrate_app_config(log):
    def _migrate(config):
        if not isinstance(config, dict):
            raise vol.Invalid("App config must be a dictionary!")
        name = config.get("name")
        if not name:
            raise vol.Invalid("Invalid app config!")
        if config.get("startup") in ("before", "after"):
            value = config["startup"]
            log("App '%s' uses deprecated 'startup' value '%s'.", name, value)
            if value == "before":
                config["startup"] = AppStartup.SERVICES
            elif value == "after":
                config["startup"] = AppStartup.APPLICATION
        if "auto_uart" in config:
            log("App '%s' uses deprecated 'auto_uart'; use 'uart' instead.", name)
            config["uart"] = config.pop("auto_uart")
        if "devices" in config and any(":" in line for line in config["devices"]):
            log(
                "App '%s' uses a deprecated 'devices' format; use a list of paths only.",
                name,
            )
            config["devices"] = [line.split(":")[0] for line in config["devices"]]
        if "tmpfs" in config and not isinstance(config["tmpfs"], bool):
            log(
                "App '%s' uses a deprecated 'tmpfs' format; use a boolean instead.",
                name,
            )
            config["tmpfs"] = True
        for entry in ("snapshot_exclude", "snapshot_post", "snapshot_pre", "snapshot"):
            if entry in config:
                new_entry = entry.replace("snapshot", "backup")
                config[new_entry] = config.pop(entry)
                log(
                    "App '%s' uses deprecated config '%s'; use '%s' instead.",
                    name,
                    entry,
                    new_entry,
                )
        volumes = []
        for entry in config.get("map", []):
            if isinstance(entry, dict):
                if "type" not in entry:
                    log(
                        "App '%s' has an invalid map entry missing the 'type' field, skipping: %s",
                        name,
                        entry,
                    )
                    continue
                volumes.append(entry)
            if isinstance(entry, str):
                result = RE_VOLUME.match(entry)
                if not result:
                    log(
                        "App '%s' has an invalid map entry, skipping: %s",
                        name,
                        entry,
                    )
                    continue
                volumes.append(
                    {
                        "type": result.group(1),
                        "read_only": result.group(2) != "rw",
                    }
                )
        config["map"] = volumes
        if any(volume["type"] == MappingType.CONFIG for volume in volumes):
            if any(
                volume
                and volume["type"]
                in {
                    MappingType.APP_CONFIG,
                    MappingType.ADDON_CONFIG,
                    MappingType.HOMEASSISTANT_CONFIG,
                }
                for volume in volumes
            ):
                log(
                    "App '%s' uses incompatible map options; '%s', '%s', and '%s' are ignored when '%s' is included.",
                    name,
                    MappingType.APP_CONFIG,
                    MappingType.ADDON_CONFIG,
                    MappingType.HOMEASSISTANT_CONFIG,
                    MappingType.CONFIG,
                )
            else:
                log(
                    "App '%s' uses deprecated map option '%s'; use '%s' instead.",
                    name,
                    MappingType.CONFIG,
                    MappingType.HOMEASSISTANT_CONFIG,
                )
        volume_types = {volume["type"] for volume in volumes}
        for app_mapping_type, legacy_mapping_type in (
            (MappingType.LOCAL_APPS, MappingType.ADDONS),
            (MappingType.ALL_APP_CONFIGS, MappingType.ALL_ADDON_CONFIGS),
            (MappingType.APP_CONFIG, MappingType.ADDON_CONFIG),
        ):
            if {app_mapping_type, legacy_mapping_type} <= volume_types:
                log(
                    "App '%s' uses incompatible map options '%s' and '%s'; legacy option '%s' will be ignored.",
                    name,
                    app_mapping_type,
                    legacy_mapping_type,
                    legacy_mapping_type,
                )
        return config

    return _migrate


_SCHEMA_APP_CONFIG = vol.Schema(
    {
        vol.Required("name"): str,
        vol.Required("version"): version_tag,
        vol.Required("slug"): vol.Match(RE_SLUG_FIELD),
        vol.Required("description"): str,
        vol.Required("arch"): [vol.In(ARCH_ALL_COMPAT)],
        vol.Optional("machine"): vol.All([vol.Match(RE_MACHINE)], vol.Unique()),
        vol.Optional("url"): vol.Url(),
        vol.Optional("startup", default=AppStartup.APPLICATION): vol.Coerce(AppStartup),
        vol.Optional("boot", default=AppBootConfig.AUTO): vol.Coerce(AppBootConfig),
        vol.Optional("log_format", default=LogFormatter.PLAIN): vol.Coerce(LogFormatter),
        vol.Optional("init", default=True): vol.Boolean(),
        vol.Optional("advanced", default=False): vol.Boolean(),
        vol.Optional("stage", default=AppStage.STABLE): vol.Coerce(AppStage),
        vol.Optional("ports"): docker_ports,
        vol.Optional("ports_description"): docker_ports_description,
        vol.Optional("watchdog"): vol.Match(
            r"^(?:https?|\[PROTO:\w+\]|tcp):\/\/\[HOST\]:(\[PORT:\d+\]|\d+).*$"
        ),
        vol.Optional("webui"): vol.Match(
            r"^(?:https?|\[PROTO:\w+\]):\/\/\[HOST\]:\[PORT:\d+\].*$"
        ),
        vol.Optional("ingress", default=False): vol.Boolean(),
        vol.Optional("ingress_port", default=8099): vol.Any(network_port, vol.Equal(0)),
        vol.Optional("ingress_entry"): str,
        vol.Optional("ingress_stream", default=False): vol.Boolean(),
        vol.Optional("panel_icon", default="mdi:puzzle"): str,
        vol.Optional("panel_title"): str,
        vol.Optional("panel_admin", default=True): vol.Boolean(),
        vol.Optional("homeassistant"): version_tag,
        vol.Optional("host_network", default=False): vol.Boolean(),
        vol.Optional("host_pid", default=False): vol.Boolean(),
        vol.Optional("host_ipc", default=False): vol.Boolean(),
        vol.Optional("host_uts", default=False): vol.Boolean(),
        vol.Optional("host_dbus", default=False): vol.Boolean(),
        vol.Optional("devices"): [str],
        vol.Optional("udev", default=False): vol.Boolean(),
        vol.Optional("tmpfs", default=False): vol.Boolean(),
        vol.Optional("map", default=list): [
            vol.Schema(
                {
                    vol.Required("type"): vol.Coerce(MappingType),
                    vol.Optional("read_only", default=True): bool,
                    vol.Optional("path"): str,
                }
            )
        ],
        vol.Optional("environment"): {vol.Match(r"\w*"): str},
        vol.Optional("privileged"): [vol.Coerce(Capabilities)],
        vol.Optional("apparmor", default=True): vol.Boolean(),
        vol.Optional("full_access", default=False): vol.Boolean(),
        vol.Optional("audio", default=False): vol.Boolean(),
        vol.Optional("video", default=False): vol.Boolean(),
        vol.Optional("gpio", default=False): vol.Boolean(),
        vol.Optional("usb", default=False): vol.Boolean(),
        vol.Optional("uart", default=False): vol.Boolean(),
        vol.Optional("devicetree", default=False): vol.Boolean(),
        vol.Optional("kernel_modules", default=False): vol.Boolean(),
        vol.Optional("realtime", default=False): vol.Boolean(),
        vol.Optional("hassio_api", default=False): vol.Boolean(),
        vol.Optional("hassio_role", default=ROLE_DEFAULT): vol.In(ROLE_ALL),
        vol.Optional("homeassistant_api", default=False): vol.Boolean(),
        vol.Optional("supervisor_api_tcp"): vol.Boolean(),
        vol.Optional("stdin", default=False): vol.Boolean(),
        vol.Optional("legacy", default=False): vol.Boolean(),
        vol.Optional("docker_api", default=False): vol.Boolean(),
        vol.Optional("auth_api", default=False): vol.Boolean(),
        vol.Optional("services"): [vol.Match(RE_SERVICE)],
        vol.Optional("discovery"): [str],
        vol.Optional("backup_exclude"): [str],
        vol.Optional("backup_pre"): str,
        vol.Optional("backup_post"): str,
        vol.Optional("backup", default=AppBackupMode.HOT): vol.Coerce(AppBackupMode),
        vol.Optional("options", default={}): dict,
        vol.Optional("schema", default={}): vol.Any(
            vol.Schema({str: SCHEMA_ELEMENT}),
            False,
        ),
        vol.Optional("image"): docker_image,
        vol.Optional("ulimits", default=dict): vol.Any(
            {str: vol.Coerce(int)},
            {
                str: vol.Any(
                    vol.Coerce(int),
                    vol.Schema(
                        {
                            vol.Required("soft"): vol.Coerce(int),
                            vol.Required("hard"): vol.Coerce(int),
                        }
                    ),
                )
            },
        ),
        vol.Optional("timeout", default=10): vol.All(
            vol.Coerce(int), vol.Range(min=10, max=300)
        ),
        vol.Optional("journald", default=False): vol.Boolean(),
        vol.Optional("breaking_versions", default=list): [version_tag],
    },
    extra=vol.REMOVE_EXTRA,
)


def log_advisory(message, *args):
    if args:
        message = message % args
    print(f"Supervisor advisory: {message}", file=sys.stderr)


SCHEMA_APP_CONFIG = vol.All(
    _migrate_app_config(log_advisory),
    _warn_app_config(log_advisory),
    _SCHEMA_APP_CONFIG,
)

SCHEMA_REPOSITORY_CONFIG = vol.Schema(
    {
        vol.Required("name"): str,
        vol.Optional("url"): vol.Url(),
        vol.Optional("maintainer"): str,
    },
    extra=vol.REMOVE_EXTRA,
)


def rating_security(app):
    rating = 5
    if app.apparmor == SECURITY_DISABLE:
        rating += -1
    elif app.apparmor == SECURITY_PROFILE:
        rating += 1
    if app.with_ingress:
        rating += 2
    elif not app.host_network and not any(
        port is not None for port in (app.data.get("ports") or {}).values()
    ):
        rating += 2
    elif app.access_auth_api:
        rating += 1
    if app.signed:
        rating += 1
    if (
        any(
            privilege in app.privileged
            for privilege in (
                Capabilities.BPF,
                Capabilities.CHECKPOINT_RESTORE,
                Capabilities.DAC_READ_SEARCH,
                Capabilities.NET_ADMIN,
                Capabilities.NET_RAW,
                Capabilities.PERFMON,
                Capabilities.SYS_ADMIN,
                Capabilities.SYS_MODULE,
                Capabilities.SYS_PTRACE,
                Capabilities.SYS_RAWIO,
            )
        )
        or app.with_kernel_modules
    ):
        rating += -1
    if app.hassio_role == ROLE_MANAGER:
        rating += -1
    elif app.hassio_role == ROLE_ADMIN:
        rating += -2
    if app.host_network:
        rating += -1
    if app.host_pid:
        rating += -2
    if app.host_uts and Capabilities.SYS_ADMIN in app.privileged:
        rating += -1
    if app.access_docker_api or app.with_full_access:
        rating = 1
    return max(min(8, rating), 1)


def reject_unknown_keys(raw, validated, label):
    unknown = sorted(set(raw) - set(validated))
    if unknown:
        raise AssertionError(
            f"{label} contains keys Supervisor {SUPERVISOR_VERSION} would ignore: {unknown}"
        )


def expect_invalid(raw_config, label, mutate):
    candidate = copy.deepcopy(raw_config)
    mutate(candidate)
    try:
        SCHEMA_APP_CONFIG(candidate)
    except vol.Invalid:
        return
    raise AssertionError(
        f"Supervisor {SUPERVISOR_VERSION} schema accepted invalid manifest: {label}"
    )


def main():
    root = Path(__file__).resolve().parent.parent

    raw_config = yaml.safe_load((root / "ring-mqtt" / "config.yaml").read_text())
    if not isinstance(raw_config, dict):
        raise AssertionError("ring-mqtt/config.yaml is not a mapping")
    config = SCHEMA_APP_CONFIG(copy.deepcopy(raw_config))
    reject_unknown_keys(raw_config, config, "ring-mqtt/config.yaml")

    dockerfile = (root / "ring-mqtt" / "Dockerfile").read_text()
    match = re.search(r"^ARG BUILD_VERSION=(\S+)$", dockerfile, re.M)
    if not match or match.group(1) != str(raw_config["version"]):
        raise AssertionError(
            "ring-mqtt/config.yaml version does not match Dockerfile ARG BUILD_VERSION"
        )

    raw_repository = yaml.safe_load((root / "repository.yaml").read_text())
    if not isinstance(raw_repository, dict):
        raise AssertionError("repository.yaml is not a mapping")
    repository = SCHEMA_REPOSITORY_CONFIG(copy.deepcopy(raw_repository))
    reject_unknown_keys(raw_repository, repository, "repository.yaml")

    app = SimpleNamespace(
        data=config,
        apparmor=SECURITY_DEFAULT if config["apparmor"] else SECURITY_DISABLE,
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
    rating = rating_security(app)
    if rating != 7:
        raise AssertionError(f"Unexpected Supervisor security rating: {rating}")

    expect_invalid(
        raw_config, "missing version", lambda candidate: candidate.pop("version")
    )
    expect_invalid(
        raw_config,
        "invalid architecture",
        lambda candidate: candidate.__setitem__("arch", ["noarch"]),
    )
    expect_invalid(
        raw_config,
        "invalid service role",
        lambda candidate: candidate.__setitem__("services", ["mqtt:maybe"]),
    )
    expect_invalid(
        raw_config,
        "invalid schema element",
        lambda candidate: candidate["schema"].__setitem__("debug", "boolean"),
    )

    print(
        f"Supervisor {SUPERVISOR_VERSION} ({SUPERVISOR_COMMIT[:12]}): "
        f"valid ring-mqtt/config.yaml {config['version']} "
        f"({', '.join(config['arch'])}, security rating {rating})"
    )
    print(f"Supervisor {SUPERVISOR_VERSION}: valid repository.yaml")
    print("Supervisor manifest schema checks passed.")


if __name__ == "__main__":
    main()
