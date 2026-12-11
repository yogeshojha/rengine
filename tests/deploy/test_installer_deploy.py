import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(
    not (ROOT / "docker-compose.prod.yml").is_file(),
    reason="deployment files are not mounted here",
)

BASH = shutil.which("bash") or "/bin/bash"
ROOTLESS = '["name=seccomp,profile=builtin","name=rootless"]'


def _text(name: str) -> str:
    return (ROOT / name).read_text()


def _function(text: str, name: str) -> str:
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"{name}() {{"))
    if lines[start].rstrip().endswith("}"):
        return lines[start] + "\n"
    body, heredoc = [], None
    for line in lines[start:]:
        body.append(line)
        if heredoc:
            heredoc = None if line == heredoc else heredoc
            continue
        opened = re.search(r"<<'?(\w+)'?", line)
        if opened:
            heredoc = opened.group(1)
        elif line == "}":
            break
    return "\n".join(body) + "\n"


def _bash(script: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(  # noqa: S603
        [BASH, "-c", "set -eo pipefail\n" + script],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def _sandbox(home: Path, script: str, *names: str) -> subprocess.CompletedProcess:
    text = _text("install.sh")
    prelude = "".join(
        _function(text, name)
        for name in (
            "die",
            "say",
            "step",
            "env_get",
            "env_set",
            "published_port",
            *names,
        )
    )
    return _bash(f'{prelude}\nRENGINE_HOME="{home}"\n{script}', home)


def _shim(tmp_path: Path, name: str, body: str) -> Path:
    shim = tmp_path / "shim"
    shim.mkdir(exist_ok=True)
    (shim / name).write_text(f"#!/bin/sh\n{body}")
    (shim / name).chmod(0o755)
    return shim


def _env(path: Path) -> dict[str, str]:
    return dict(
        line.split("=", 1) for line in path.read_text().splitlines() if "=" in line
    )


# ---------- a kept install moves only once its images are in ----------

DEPLOY = (
    "refresh_keep",
    "next_compose",
    "apply_release",
    "discard_release",
    "copy_release",
    "pull_failed",
    "quiesce",
    "start_failed",
    "build_failed",
    "clear_build_cache",
    "deploy",
    "recreate_caddy",
)

DOCKER_LOG = """echo "$* RENGINE_TAG=$RENGINE_TAG" >>"$LOG"
case "$*" in
  *" pull") exit "$PULL" ;;
  *" build "*) exit "${BUILT:-0}" ;;
  "builder prune -f") echo "Total reclaimed space: 5.2GB" ;;
  "manifest inspect"*) exit 0 ;;
  "compose up -d --remove-orphans") exit "$UP" ;;
esac
"""


def _release(root: Path, label: str) -> Path:
    (root / "deploy").mkdir(parents=True)
    (root / "scripts").mkdir()
    (root / "docker-compose.prod.yml").write_text(f"# {label}\n")
    (root / "deploy/rengine").write_text(f"# {label}\n")
    (root / "deploy/seccomp-chromium.json").write_text("{}\n")
    (root / "scripts/backup.sh").write_text(f"# {label}\n")
    return root


def _settings(*names: str) -> str:
    lines = _text("install.sh").splitlines()
    return "\n".join(
        next(line for line in lines if line.startswith(f"{name}=")) for name in names
    )


def _upgrade(
    tmp_path: Path,
    pull: int,
    up: int = 0,
    backup: bool = False,
    build: bool = False,
    mem: int = 16,
    built: int = 0,
) -> tuple[subprocess.CompletedProcess, Path]:
    home = tmp_path / "home"
    _release(home, "3.0.0")
    if backup:
        (home / "backups").mkdir()
        (home / "scripts/backup.sh").write_text(
            '#!/bin/sh\ntouch "$2/rengine-20261123T000000Z-db.tar"\n'
        )
        (home / "scripts/backup.sh").chmod(0o755)
    (home / "bin").mkdir()
    shutil.copy(home / "deploy/rengine", home / "bin/rengine")
    (home / ".env").write_text(
        "RENGINE_IMAGE=yogeshojha/rengine\nRENGINE_TAG=3.0.0\nRENGINE_SRC=\n"
    )
    (home / "ports.yml").write_text("services: {}\n")
    src = _release(tmp_path / "src", "3.0.1")
    shim = _shim(tmp_path, "docker", DOCKER_LOG)
    done = _sandbox(
        home,
        f'export PATH="{shim}:$PATH" LOG="{tmp_path}/docker.log" PULL={pull} UP={up} '
        f"BUILT={built}\n"
        f"{_settings('BUILD_ALONE_BELOW_GB', 'WORKER_SERVICES', 'WORKERS_STOPPED')}\n"
        f"MEM_GB={mem} "
        f'CHECKOUT=0 GIT_TAG=v3.0.1 SRC_DIR="{src}" SCRIPT_DIR="{src}" IMAGE_FLAGGED=0 '
        f"IMAGE_PREFIX=yogeshojha/rengine BUILD={int(build)} BUILT_SERVICES=(api) "
        f"NO_BACKUP={int(not backup)} KEEP_SETTINGS=1 "
        "RECONFIGURE=0 UPGRADE=0 CLI=rengine STAGED=0 NEXT_COMPOSE=docker-compose.prod.yml\n"
        "refresh_keep\ndeploy",
        *DEPLOY,
    )
    return done, home


def test_a_failed_pull_leaves_the_install_on_its_release(tmp_path):
    done, home = _upgrade(tmp_path, pull=1)
    assert done.returncode == 1
    assert "The install stays on 3.0.0." in done.stderr
    assert _env(home / ".env")["RENGINE_TAG"] == "3.0.0"
    assert (home / "docker-compose.prod.yml").read_text() == "# 3.0.0\n"
    assert (home / "bin/rengine").read_text() == "# 3.0.0\n"
    assert not (home / "docker-compose.prod.yml.new").exists()
    log = (tmp_path / "docker.log").read_text()
    assert (
        "compose -f docker-compose.prod.yml.new -f ports.yml pull RENGINE_TAG=3.0.1"
        in log
    )
    assert "up -d" not in log


def test_a_pulled_release_replaces_the_files_before_the_start(tmp_path):
    done, home = _upgrade(tmp_path, pull=0)
    assert done.returncode == 0, done.stderr
    assert _env(home / ".env")["RENGINE_TAG"] == "3.0.1"
    assert (home / "docker-compose.prod.yml").read_text() == "# 3.0.1\n"
    assert (home / "bin/rengine").read_text() == "# 3.0.1\n"
    assert not (home / "docker-compose.prod.yml.new").exists()
    log = (tmp_path / "docker.log").read_text()
    assert log.index(" pull ") < log.index("compose stop")
    assert log.index("compose stop") < log.index("compose up -d --remove-orphans")


def test_a_failed_start_after_an_upgrade_names_the_way_back(tmp_path):
    done, home = _upgrade(tmp_path, pull=0, up=1, backup=True)
    assert done.returncode == 1
    assert "To return to 3.0.0: rengine update v3.0.0 --no-backup" in done.stderr
    snapshot = home / "backups/rengine-20261123T000000Z-db.tar"
    assert f"The database before the update: rengine restore {snapshot}" in (
        done.stderr
    )
    assert "the update to 3.0.1 did not complete" in done.stderr


def test_a_failed_start_after_a_source_build_names_the_checkout(tmp_path):
    done, _ = _upgrade(tmp_path, pull=0, up=1, build=True)
    assert done.returncode == 1
    assert (
        "To return to 3.0.0: check out v3.0.0, then run install.sh --build --no-backup"
        in done.stderr
    )
    assert "rengine restore" not in done.stderr
    assert "the update to 3.0.1 did not complete" in done.stderr


_WORKERS = "compose stop worker-default worker-scans worker-control worker-beat"


def test_a_build_below_12_gb_stops_the_workers_before_it_builds(tmp_path):
    done, home = _upgrade(tmp_path, pull=0, build=True, mem=7)
    assert done.returncode == 0, done.stderr
    log = (tmp_path / "docker.log").read_text()
    assert log.index(_WORKERS) < log.index(" build api")
    assert log.index(" build api") < log.index("compose stop api")
    assert _env(home / ".env")["RENGINE_SRC"]


def test_a_build_with_12_gb_keeps_the_workers_running(tmp_path):
    done, _ = _upgrade(tmp_path, pull=0, build=True, mem=12)
    assert done.returncode == 0, done.stderr
    assert _WORKERS not in (tmp_path / "docker.log").read_text()


def test_a_failed_build_starts_the_stopped_workers_again(tmp_path):
    done, home = _upgrade(tmp_path, pull=0, build=True, mem=7, built=1)
    assert done.returncode == 1
    assert "the api image build failed" in done.stderr
    log = (tmp_path / "docker.log").read_text()
    assert log.index(_WORKERS) < log.index(
        "compose start worker-default worker-scans worker-control worker-beat"
    )
    assert "builder prune" not in log
    assert _env(home / ".env")["RENGINE_TAG"] == "3.0.0"


def test_a_build_clears_the_build_cache_once_the_stack_starts(tmp_path):
    done, _ = _upgrade(tmp_path, pull=0, build=True)
    assert done.returncode == 0, done.stderr
    log = (tmp_path / "docker.log").read_text()
    assert log.index("compose up -d --remove-orphans") < log.index("builder prune -f")
    assert "Total reclaimed space: 5.2GB" in done.stdout


def test_a_pull_leaves_the_build_cache(tmp_path):
    done, _ = _upgrade(tmp_path, pull=0)
    assert done.returncode == 0, done.stderr
    assert "builder prune" not in (tmp_path / "docker.log").read_text()


def test_a_failed_start_after_a_build_leaves_the_build_cache(tmp_path):
    done, _ = _upgrade(tmp_path, pull=0, up=1, build=True)
    assert done.returncode == 1
    assert "builder prune" not in (tmp_path / "docker.log").read_text()


# ---------- port flags on an existing install ----------

PORTS = (
    "load_existing",
    "kept_reachability",
    "published_ui_port",
    "kept_mode",
    "ask_reachability",
    "valid_ipv4",
    "valid_hostname",
    "valid_port",
    "port_free",
    "ask_api",
    "check_certificate",
    "ports_yml",
    "write_ports",
    "update_env",
)

PORT_FLOW = """INTERACTIVE=0 MODE= TLS_CERT= FORCE=1 KEEP_SETTINGS=0 RECONFIGURE=0 KEEP_MODE=0
ADMIN_USERNAME= ADMIN_EMAIL= ADMIN_PASSWORD=
load_existing
[ "$KEEP_MODE" -eq 0 ] || kept_mode
ask_reachability
ask_api
check_certificate
update_env
write_ports
echo "$KEEP_SETTINGS $RECONFIGURE $PUBLIC_ORIGIN"
"""


def _ports(tmp_path: Path, env: str, ports: str, flags: str):
    (tmp_path / ".env").write_text(
        "COMPOSE_FILE=docker-compose.prod.yml:ports.yml\nSECRET_KEY=k\n"
        "POSTGRES_PASSWORD=p\nREDIS_PASSWORD=r\nFLOWER_PASSWORD=f\nACME_EMAIL=\n"
        "CORS_ORIGINS=\n" + env
    )
    (tmp_path / "ports.yml").write_text(ports)
    done = _sandbox(tmp_path, flags + "\n" + PORT_FLOW, *PORTS)
    published = yaml.safe_load((tmp_path / "ports.yml").read_text())["services"]
    return done, published


IP_PORTS = (
    'services:\n  caddy:\n    ports:\n      - "0.0.0.0:443:443"\n'
    '      - "0.0.0.0:80:80"\n  api:\n    ports:\n      - "127.0.0.1:8000:8000"\n'
)


def test_ui_port_and_no_api_port_reconfigure_a_kept_install(tmp_path):
    done, published = _ports(
        tmp_path,
        "PUBLIC_ORIGIN=https://10.0.0.5\nRENGINE_HOST=\nTLS_MODE=ip\n",
        IP_PORTS,
        "UI_PORT=8443 API_PORT= API_FLAGGED=0 NO_API=1",
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.split()[-3:] == ["0", "1", "https://10.0.0.5:8443"]
    assert published == {"caddy": {"ports": ["0.0.0.0:8443:443"]}}
    assert _env(tmp_path / ".env")["PUBLIC_ORIGIN"] == "https://10.0.0.5:8443"


def test_api_port_on_a_kept_own_certificate_install_keeps_the_certificate(tmp_path):
    done, published = _ports(
        tmp_path,
        "PUBLIC_ORIGIN=https://rengine.corp\nRENGINE_HOST=\nTLS_MODE=cert\n",
        IP_PORTS,
        "UI_PORT= API_PORT=9000 API_FLAGGED=1 NO_API=0",
    )
    assert done.returncode == 0, done.stderr
    assert "Checking the certificate" not in done.stdout
    assert published["caddy"]["ports"] == ["0.0.0.0:443:443", "0.0.0.0:80:80"]
    assert published["api"]["ports"] == ["127.0.0.1:9000:8000"]


def test_ui_port_on_a_kept_domain_install_is_refused(tmp_path):
    done, _ = _ports(
        tmp_path,
        "PUBLIC_ORIGIN=https://asm.example.com\nRENGINE_HOST=asm.example.com\n"
        "TLS_MODE=domain\n",
        'services:\n  caddy:\n    ports:\n      - "0.0.0.0:443:443"\n',
        "UI_PORT=8443 API_PORT= API_FLAGGED=0 NO_API=0",
    )
    assert done.returncode == 1
    assert "a domain install publishes the UI on 443" in done.stderr


# ---------- rootless docker ----------


def _rootless(tmp_path: Path, options: str, script: str) -> subprocess.CompletedProcess:
    shim = _shim(tmp_path, "docker", f"echo '{options}'\n")
    (tmp_path / "start").write_text("1024\n")
    return _sandbox(
        tmp_path,
        f'PATH="{shim}:$PATH" PORT_START_FILE="{tmp_path}/start" FORCE=0 RECONFIGURE=0\n'
        f"{script}\ncheck_rootless",
        "ports_yml",
        "host_ports",
        "check_rootless",
    )


@pytest.mark.parametrize(
    ("script", "message"),
    [
        ("MODE=ip UI_PORT=443 API_PORT=", "Pass --ui-port 1024 or above"),
        ("MODE=local UI_PORT=8080 API_PORT=800", "Pass --api-port 1024 or above"),
        ("MODE=domain UI_PORT=443 API_PORT=", "Let's Encrypt needs 443 and 80"),
    ],
)
def test_rootless_docker_refuses_a_privileged_port(tmp_path, script, message):
    done = _rootless(tmp_path, ROOTLESS, script)
    assert done.returncode == 1
    assert message in done.stderr


def test_rootless_docker_takes_an_unprivileged_port(tmp_path):
    assert (
        _rootless(tmp_path, ROOTLESS, "MODE=ip UI_PORT=8443 API_PORT=").returncode == 0
    )
    assert (
        _rootless(
            tmp_path, '["name=seccomp"]', "MODE=ip UI_PORT=443 API_PORT="
        ).returncode
        == 0
    )


def test_a_reconfigure_keeps_the_ports_it_publishes(tmp_path):
    (tmp_path / "ports.yml").write_text(IP_PORTS)
    kept = "RECONFIGURE=1 MODE=ip UI_PORT=443 API_PORT="
    assert _rootless(tmp_path, ROOTLESS, kept).returncode == 0
    domain = "RECONFIGURE=1 MODE=domain UI_PORT=443 API_PORT=8000"
    assert _rootless(tmp_path, ROOTLESS, domain).returncode == 0
    added = _rootless(
        tmp_path, ROOTLESS, "RECONFIGURE=1 MODE=ip UI_PORT=443 API_PORT=800"
    )
    assert added.returncode == 1
    assert "Pass --api-port 1024 or above" in added.stderr


def test_rootlesskit_with_the_bind_capability_takes_a_privileged_port(tmp_path):
    _shim(tmp_path, "rootlesskit", "exit 0\n")
    _shim(tmp_path, "getcap", 'echo "$1 cap_net_bind_service=ep"\n')
    assert (
        _rootless(tmp_path, ROOTLESS, "MODE=domain UI_PORT=443 API_PORT=").returncode
        == 0
    )


def test_ports_are_checked_before_anything_is_written():
    main = _function(_text("install.sh"), "main")
    asked = main.index("  check_rootless\n")
    assert main.index("  ask_api\n") < asked
    assert asked < main.index("    update_env\n")
    assert asked < main.index("    write_files\n")
    assert (
        "    choose_kept_subnet\n    check_certificate\n    install_certificate\n"
        "    save_subnet\n"
    ) in main


# ---------- the docker network ----------

NETWORK = """case "$*" in
  "network inspect rengine3_default") exit "$OURS" ;;
  "network ls -q") echo n1 ;;
  "network inspect"*) printf '%b' "$NETS" ;;
esac
"""


def _subnet(
    tmp_path: Path, nets: str, routes: str, script: str = "pick_subnet", force: int = 0
):
    shim = _shim(tmp_path, "docker", NETWORK)
    _shim(tmp_path, "ip", "printf '%b' \"$ROUTES\"\n")
    return _sandbox(
        tmp_path,
        f'export PATH="{shim}:$PATH" NETS="{nets}" ROUTES="{routes}" OURS=1\n'
        f"DOCKER_SUBNET=172.29.0.0/24 CADDY_ADDR=172.29.0.253 FORCE={force}\n"
        f'{script}\necho "$DOCKER_SUBNET $CADDY_ADDR"',
        "ip_int",
        "taken_subnets",
        "cidr_int",
        "pick_subnet",
        "choose_kept_subnet",
        "save_subnet",
        "kept_subnet",
    )


@pytest.mark.parametrize(
    ("nets", "routes", "picked"),
    [
        ("", "", "172.29.0.0/24 172.29.0.253"),
        (
            "rengine3_default 172.29.0.0/24 \\n",
            "172.29.0.0/24 dev br-abc proto kernel scope link src 172.29.0.1 linkdown\\n"
            "172.17.0.0/16 dev docker0 proto kernel scope link src 172.17.0.1\\n",
            "172.29.0.0/24 172.29.0.253",
        ),
        (
            "bridge 172.17.0.0/16 fd00::/64 \\nvpn 172.29.0.0/24 172.29.1.0/24 \\n",
            "default via 10.0.0.1 dev eth0\\n172.29.2.0/23 dev tun0\\n10.0.0.1 dev wg0\\n",
            "172.29.4.0/24 172.29.4.253",
        ),
        ("", "172.29.0.0/16 dev tun0\\n", "172.30.0.0/24 172.30.0.253"),
        (
            "",
            "0.0.0.0/1 via 10.8.0.1 dev tun0\\n128.0.0.0/1 via 10.8.0.1 dev tun0\\n"
            "default via 192.168.1.1 dev eth0\\n",
            "172.29.0.0/24 172.29.0.253",
        ),
        ("", "172.16.0.0/12 dev tun0\\n", "172.29.0.0/24 172.29.0.253"),
        (
            "vpn 172.29.0.0/24 \\n",
            "172.16.0.0/12 dev tun0\\n",
            "172.29.1.0/24 172.29.1.253",
        ),
    ],
)
def test_the_docker_network_takes_the_first_free_subnet(tmp_path, nets, routes, picked):
    done = _subnet(tmp_path, nets, routes)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == picked


def test_force_takes_a_subnet_a_route_covers(tmp_path):
    done = _subnet(tmp_path, "", "172.29.0.0/16 dev tun0\\n", force=1)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "172.29.0.0/24 172.29.0.253"


def test_docker_networks_over_every_subnet_are_refused(tmp_path):
    done = _subnet(tmp_path, "pool 172.16.0.0/12 \\n", "")
    assert done.returncode == 1
    assert "docker network prune" in done.stderr


def test_a_kept_install_keeps_its_subnet_under_a_covering_route(tmp_path):
    (tmp_path / ".env").write_text(
        "DOCKER_SUBNET=172.29.3.0/24\nCADDY_ADDR=172.29.3.253\nTRUSTED_PROXIES=172.29.3.253\n"
    )
    done = _subnet(tmp_path, "", "172.16.0.0/12 dev tun0\\n", "kept_subnet")
    assert done.returncode == 0, done.stderr
    assert "moves" not in done.stdout
    assert _env(tmp_path / ".env")["DOCKER_SUBNET"] == "172.29.3.0/24"


def test_a_kept_install_moves_an_overlapping_subnet_alone(tmp_path):
    (tmp_path / ".env").write_text(
        "DOCKER_SUBNET=172.29.0.0/24\nCADDY_ADDR=172.29.0.253\nTRUSTED_PROXIES=172.29.0.253\n"
    )
    done = _subnet(tmp_path, "", "", "kept_subnet")
    assert done.returncode == 0, done.stderr
    assert _env(tmp_path / ".env")["DOCKER_SUBNET"] == "172.29.0.0/24"
    done = _subnet(tmp_path, "vpn 172.29.0.0/24 \\n", "", "kept_subnet")
    assert done.returncode == 0, done.stderr
    env = _env(tmp_path / ".env")
    assert env["DOCKER_SUBNET"] == "172.29.1.0/24"
    assert env["CADDY_ADDR"] == env["TRUSTED_PROXIES"] == "172.29.1.253"


# ---------- the initial password ----------


def test_a_kept_install_names_where_the_initial_password_is(tmp_path):
    (tmp_path / "api.env").write_text(
        "ADMIN_USERNAME=rengine\nADMIN_PASSWORD=0a1b2c3d4e5f6a7b8c\n"
    )
    done = _sandbox(
        tmp_path,
        "KEEP_SETTINGS=1 RECONFIGURE=0 MODE=local PUBLIC_ORIGIN=http://localhost:8080 "
        "API_PORT= CLI=rengine\nsummary",
        "initial_password",
        "summary",
    )
    assert done.returncode == 0, done.stderr
    assert "admin credentials unchanged" in done.stdout
    assert (
        f"The initial password for rengine is stored in {tmp_path}/api.env."
        in done.stdout
    )
    assert "It is not updated when the password changes." in done.stdout
    assert "0a1b2c3d4e5f6a7b8c" not in done.stdout


def test_a_kept_install_names_the_initial_password_when_the_api_is_silent(tmp_path):
    (tmp_path / "api.env").write_text(
        "ADMIN_USERNAME=rengine\nADMIN_PASSWORD=0a1b2c3d4e5f6a7b8c\n"
    )
    done = _sandbox(
        tmp_path,
        "curl() { return 1; }\nsleep() { :; }\n"
        "KEEP_SETTINGS=1 RECONFIGURE=0 GENERATED_PASSWORD=0 MODE=local "
        "PUBLIC_ORIGIN=http://localhost:8080 CLI=rengine\nwait_healthy",
        "initial_password",
        "wait_healthy",
    )
    assert done.returncode == 1
    assert (
        f"The initial password for rengine is stored in {tmp_path}/api.env.\n"
        "It is not updated when the password changes.\n" in done.stdout
    )
    assert "0a1b2c3d4e5f6a7b8c" not in done.stdout


def test_a_generated_password_is_changed_on_profile(tmp_path):
    done = _sandbox(
        tmp_path,
        "KEEP_SETTINGS=0 RECONFIGURE=0 GENERATED_PASSWORD=1 MODE=local "
        "PUBLIC_ORIGIN=http://localhost:8080 API_PORT= CLI=rengine "
        "ADMIN_USERNAME=rengine ADMIN_PASSWORD=0a1b2c3d4e5f6a7b8c\nsummary",
        "summary",
    )
    assert done.returncode == 0, done.stderr
    assert f"Stored in {tmp_path}/api.env. Change it on Profile." in done.stdout


@pytest.mark.parametrize(
    ("kept", "reconfigured", "printed"),
    [(0, 0, True), (1, 0, False), (0, 1, False)],
)
def test_only_a_new_install_points_to_setup_in_the_browser(
    tmp_path, kept, reconfigured, printed
):
    done = _sandbox(
        tmp_path,
        f"KEEP_SETTINGS={kept} RECONFIGURE={reconfigured} GENERATED_PASSWORD=0 "
        "MODE=local PUBLIC_ORIGIN=http://localhost:8080 API_PORT= CLI=rengine "
        "ADMIN_USERNAME=rengine\nsummary",
        "initial_password",
        "summary",
    )
    assert done.returncode == 0, done.stderr
    assert f"Files     {tmp_path}" in done.stdout
    assert ("Setup continues in the browser" in done.stdout) is printed


def test_every_run_of_the_installer_links_the_rengine_command():
    text = _text("install.sh")
    main = _function(text, "main")
    keep = main.split("    kept_reachability\n", 1)[1].split("\n    deploy\n", 1)[0]
    reconfigure = main.split("    choose_kept_subnet\n", 1)[1].split("\n  else\n", 1)[0]
    assert "    link_cli" in keep.splitlines()
    assert "    link_cli" in reconfigure.splitlines()
    assert "  link_cli" in _function(text, "write_files").splitlines()


@pytest.mark.parametrize(
    ("src", "cli", "manage", "update"),
    [
        ("", "rengine", "rengine update", None),
        (
            "/home/ops/rengine",
            "sudo rengine",
            "sudo rengine status, sudo rengine logs, sudo rengine backup",
            "cd /home/ops/rengine && git pull && sudo bash install.sh --build",
        ),
        (
            "/srv/rengine",
            "rengine",
            "rengine status, rengine logs, rengine backup",
            "cd /srv/rengine && git pull && bash install.sh --build",
        ),
    ],
)
def test_a_source_install_is_told_how_to_update(tmp_path, src, cli, manage, update):
    (tmp_path / ".env").write_text(f"RENGINE_SRC={src}\n")
    done = _sandbox(
        tmp_path,
        "KEEP_SETTINGS=0 RECONFIGURE=0 GENERATED_PASSWORD=0 MODE=local "
        f"PUBLIC_ORIGIN=http://localhost:8080 API_PORT= CLI='{cli}' "
        "ADMIN_USERNAME=rengine\nsummary",
        "initial_password",
        "summary",
    )
    assert done.returncode == 0, done.stderr
    assert manage in done.stdout
    if update:
        assert f"Update    {update}" in done.stdout
    else:
        assert "Update " not in done.stdout


def test_admin_flags_on_an_existing_install_name_profile(tmp_path):
    (tmp_path / ".env").write_text("COMPOSE_FILE=docker-compose.prod.yml:ports.yml\n")
    done = _sandbox(
        tmp_path,
        "ADMIN_USERNAME= ADMIN_EMAIL= ADMIN_PASSWORD=0a1b2c3d4e5f\nload_existing",
        "load_existing",
    )
    assert done.returncode == 1
    assert (
        "admin credentials of an existing install are changed on Profile" in done.stderr
    )


# ---------- rengine update ----------

CURL = """case "$*" in
  *api.github.com*) echo '{"tag_name": "'"$LATEST"'"}' ;;
  *) exit 22 ;;
esac
"""


def _update(tmp_path: Path, current: str, latest: str) -> subprocess.CompletedProcess:
    (tmp_path / "bin").mkdir()
    shutil.copy(ROOT / "deploy/rengine", tmp_path / "bin/rengine")
    (tmp_path / ".env").write_text(f"RENGINE_TAG={current}\nRENGINE_SRC=\n")
    (tmp_path / "api.env").write_text("")
    shim = _shim(tmp_path, "curl", CURL)
    _shim(tmp_path, "docker", f'echo "$*" >>"{tmp_path}/docker.log"\n')
    return _bash(
        f'PATH="{shim}:$PATH" LATEST={latest} bash bin/rengine update', tmp_path
    )


def test_update_refuses_a_latest_release_older_than_the_install(tmp_path):
    done = _update(tmp_path, "3.0.1-rc.1", "v3.0.0")
    assert done.returncode == 1
    assert "the latest release, 3.0.0, is older than the installed 3.0.1-rc.1" in (
        done.stderr
    )
    assert not (tmp_path / "docker.log").exists()


def test_update_moves_a_prerelease_to_its_release(tmp_path):
    done = _update(tmp_path, "3.0.0-rc.2", "v3.0.0")
    assert "Updating 3.0.0-rc.2 to 3.0.0" in done.stdout
    assert "older than the installed" not in done.stderr
