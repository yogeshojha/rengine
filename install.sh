#!/usr/bin/env bash
# install reNgine: docker compose stack behind caddy, guided or via --help flags
set -euo pipefail

REPO="yogeshojha/rengine"
IMAGE_PREFIX="yogeshojha/rengine"
DOCKER_SUBNET="172.29.0.0/24"
CADDY_ADDR="172.29.0.253"
PORT_START_FILE=/proc/sys/net/ipv4/ip_unprivileged_port_start
# the services docker-compose.prod.yml builds, one at a time
BUILT_SERVICES=(api worker-default frontend)
# below this memory in GB, an upgrade stops the workers before it builds
BUILD_ALONE_BELOW_GB=12
WORKER_SERVICES=(worker-default worker-scans worker-control worker-beat)
# api/app/utils/validation.py:MIN_PASSWORD_LENGTH
MIN_PASSWORD_LENGTH=10

# ---------- output ----------

if [ -t 1 ]; then
  BOLD=$'\033[1m'; DIM=$'\033[2m'; RED=$'\033[31m'; RESET=$'\033[0m'
else
  BOLD=""; DIM=""; RED=""; RESET=""
fi

say() { printf '%s\n' "$*"; }
step() { printf '\n%s%s%s\n' "$BOLD" "$*" "$RESET"; }
die() { printf '%serror:%s %s\n' "$RED" "$RESET" "$*" >&2; exit 1; }

WORK=""
cleanup() { [ -t 1 ] && printf '\033[?25h'; [ -n "$WORK" ] && rm -rf "$WORK"; return 0; }
trap cleanup EXIT
trap 'cleanup; exit 130' INT TERM

# ---------- prompts ----------

SCRIPT_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

INTERACTIVE=0
attach_terminal() {
  if [ -t 0 ]; then
    INTERACTIVE=1
  elif [ -n "$SCRIPT_DIR" ] && [ -e /dev/tty ] && (exec </dev/tty) 2>/dev/null; then
    exec </dev/tty
    INTERACTIVE=1
  fi
}

CHOICE=0
choose() {
  local prompt="$1"; shift
  local opts=("$@")
  local n=${#opts[@]} idx=0 key rest i
  printf '\n%s%s%s\n' "$BOLD" "$prompt" "$RESET"
  printf '\033[?25l'
  while :; do
    i=0
    while [ "$i" -lt "$n" ]; do
      if [ "$i" -eq "$idx" ]; then
        printf '  %s> %s%s\033[K\n' "$BOLD" "${opts[$i]}" "$RESET"
      else
        printf '    %s%s%s\033[K\n' "$DIM" "${opts[$i]}" "$RESET"
      fi
      i=$((i + 1))
    done
    IFS= read -rsn1 key || key=""
    if [ "$key" = $'\x1b' ]; then
      IFS= read -rsn2 -t 1 rest || rest=""
      key="$key$rest"
    fi
    case "$key" in
      $'\x1b[A' | k) [ "$idx" -gt 0 ] && idx=$((idx - 1)) || true ;;
      $'\x1b[B' | j) [ "$idx" -lt $((n - 1)) ] && idx=$((idx + 1)) || true ;;
      "") break ;;
    esac
    printf '\033[%dA' "$n"
  done
  printf '\033[?25h'
  CHOICE=$idx
}

ANSWER=""
ask() {
  local prompt="$1" def="${2:-}"
  if [ "$INTERACTIVE" -eq 0 ]; then ANSWER="$def"; return 0; fi
  if [ -n "$def" ]; then
    read -rp "$BOLD$prompt$RESET [$def] " ANSWER || ANSWER=""
    ANSWER="${ANSWER:-$def}"
  else
    read -rp "$BOLD$prompt$RESET " ANSWER || ANSWER=""
  fi
}

ask_secret() {
  local prompt="$1"
  ANSWER=""
  [ "$INTERACTIVE" -eq 0 ] && return 0
  read -rsp "$BOLD$prompt$RESET " ANSWER || ANSWER=""
  printf '\n'
}

confirm() {
  local prompt="$1" def="${2:-n}" hint ans
  if [ "$INTERACTIVE" -eq 0 ]; then [ "$def" = y ]; return; fi
  if [ "$def" = y ]; then hint="Y/n"; else hint="y/N"; fi
  read -rp "$BOLD$prompt$RESET [$hint] " ans || ans=""
  ans="${ans:-$def}"
  case "$ans" in y | Y | yes | Yes) return 0 ;; *) return 1 ;; esac
}

# ---------- helpers ----------

rand_hex() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex "$1"
  else
    od -vN "$1" -An -tx1 /dev/urandom | tr -d ' \n'
  fi
}

valid_port() { [[ "$1" =~ ^[0-9]+$ ]] && [ "$1" -ge 1 ] && [ "$1" -le 65535 ]; }
valid_tag() { [[ "$1" =~ ^v?[0-9A-Za-z._-]+$ ]]; }
valid_ipv4() { [[ "$1" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]]; }
valid_email() { [[ "$1" =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]]; }

port_free() {
  command -v ss >/dev/null 2>&1 || return 0
  ! ss -ltnH 2>/dev/null | awk '{print $4}' | grep -Eq "[:.]$1\$"
}

env_get() { grep -E "^$1=" "$2" 2>/dev/null | head -1 | cut -d= -f2-; }

# the host port ports.yml maps to a container port
published_port() {
  sed -n "s/^ *- \"\([0-9.]*:\)\{0,1\}\([0-9]*\):$1\"\$/\2/p" "$RENGINE_HOME/ports.yml" 2>/dev/null | head -1
}

published_ui_port() {
  local port
  port="$(published_port 443)"
  printf '%s' "${port:-$(published_port 80)}"
}

write_private() { (umask 077 && rm -f "$1" && cat >"$1"); }

abs_file() {
  local path="${1/#\~/$HOME}"
  case "$path" in /*) printf '%s' "$path" ;; *) printf '%s/%s' "$PWD" "$path" ;; esac
}

valid_hostname() { [[ "$1" =~ ^[a-z0-9]([a-z0-9.-]*[a-z0-9])?\.[a-z]{2,}$ ]]; }

# ---------- flags ----------

MODE=""
RENGINE_HOST=""
SERVER_IP=""
SERVER_HOST=""
UI_PORT=""
API_PORT=""
ADMIN_USERNAME=""
ADMIN_EMAIL=""
ADMIN_PASSWORD=""
PASSWORD_STDIN=0
ACME_EMAIL=""
TLS_CERT=""
TLS_KEY=""
TLS_CLI=""
RENGINE_HOME=""
GIT_TAG=""
BUILD=0
NO_START=0
FORCE=0
NO_API=0
API_FLAGGED=0
IMAGE_FLAGGED=0
NO_BACKUP=0
UPGRADE=0

usage() {
  cat <<'EOF'
Usage: install.sh [options]

Run without flags for the guided setup.

Reachability, one of
  --domain <name>       public domain, HTTPS certificate from Let's Encrypt
  --ip [address]        server address, self-signed certificate
  --local               this machine only, no TLS

Own certificate, with --domain or --ip naming the host
  --tls-cert <file>     PEM certificate followed by its chain
  --tls-key <file>      PEM private key without a passphrase

Options
  --ui-port <port>      published UI port, fixed at 443 for Let's Encrypt
  --api-port <port>     publish the API over plain HTTP on 127.0.0.1
  --no-api-port         stop publishing the API port
  --admin-user <name>   first administrator, default rengine
  --admin-email <mail>
  --admin-password-stdin
                        read the administrator password from stdin
  --acme-email <mail>   Let's Encrypt account email
  --dir <path>          install directory
  --tag <tag>           release to install, default the latest
  --image <prefix>      image repository prefix, default yogeshojha/rengine
                        ghcr.io/yogeshojha/rengine holds the same images
  --build               build images from this checkout instead of pulling
  --no-start            write the configuration and stop
  --no-backup           skip the database snapshot taken before an upgrade
  --force               skip the memory, disk and port checks

Environment
  RENGINE_ADMIN_PASSWORD  administrator password, default a generated one
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --domain) MODE=domain; RENGINE_HOST="${2:?--domain needs a name}"; shift ;;
    --ip)
      MODE=ip
      if [ $# -gt 1 ] && [[ "${2}" != --* ]]; then SERVER_IP="$2"; shift; fi ;;
    --local) MODE=local ;;
    --ui-port) UI_PORT="${2:?}"; shift ;;
    --api-port) API_PORT="${2:?}"; API_FLAGGED=1; shift ;;
    --no-api-port) NO_API=1 ;;
    --admin-user) ADMIN_USERNAME="${2:?}"; shift ;;
    --admin-email) ADMIN_EMAIL="${2:?}"; shift ;;
    --admin-password-stdin) PASSWORD_STDIN=1 ;;
    --acme-email) ACME_EMAIL="${2:?}"; shift ;;
    --tls-cert) TLS_CERT="${2:?--tls-cert needs a file}"; shift ;;
    --tls-key) TLS_KEY="${2:?--tls-key needs a file}"; shift ;;
    --dir) RENGINE_HOME="${2:?}"; shift ;;
    --tag) GIT_TAG="${2:?}"; shift ;;
    --image) IMAGE_PREFIX="${2:?--image needs a repository prefix}"; IMAGE_FLAGGED=1; shift ;;
    --build) BUILD=1 ;;
    --no-start) NO_START=1 ;;
    --no-backup) NO_BACKUP=1 ;;
    --force) FORCE=1 ;;
    -h | --help) usage; exit 0 ;;
    *) die "unknown option: $1. See --help" ;;
  esac
  shift
done

[[ "$IMAGE_PREFIX" =~ ^[a-z0-9][a-z0-9._/:-]*$ ]] || die "not an image repository prefix: $IMAGE_PREFIX"
[ -z "$GIT_TAG" ] || valid_tag "$GIT_TAG" || die "not a release tag: $GIT_TAG"
[ -z "$ACME_EMAIL" ] || valid_email "$ACME_EMAIL" || die "not an email address: $ACME_EMAIL"

ADMIN_PASSWORD="${RENGINE_ADMIN_PASSWORD:-}"
unset RENGINE_ADMIN_PASSWORD
if [ "$PASSWORD_STDIN" -eq 1 ]; then
  [ -n "$SCRIPT_DIR" ] || die "--admin-password-stdin needs install.sh saved to a file"
  [ -t 0 ] && die "--admin-password-stdin reads the password from a pipe or a file"
  IFS= read -r ADMIN_PASSWORD || true
  [ -n "$ADMIN_PASSWORD" ] || die "no password on stdin"
fi
attach_terminal

if [ -n "$TLS_CERT$TLS_KEY" ]; then
  [ -n "$TLS_CERT" ] || die "--tls-key needs --tls-cert"
  [ -n "$TLS_KEY" ] || die "--tls-cert needs --tls-key"
  case "$MODE" in
    domain) SERVER_HOST="$RENGINE_HOST"; RENGINE_HOST="" ;;
    ip) SERVER_HOST="$SERVER_IP"; SERVER_IP="" ;;
    "") [ "$INTERACTIVE" -eq 1 ] || die "--tls-cert needs --domain <name> or --ip [address] to name the host" ;;
    *) die "--tls-cert needs --domain <name> or --ip [address] to name the host" ;;
  esac
  MODE=cert
  TLS_CERT="$(abs_file "$TLS_CERT")"
  TLS_KEY="$(abs_file "$TLS_KEY")"
fi

# ---------- environment ----------

[ "$(uname -s)" = "Linux" ] || die "Linux is required. On another OS, run the dev compose from a checkout."
case "$(uname -m)" in
  x86_64 | aarch64) ;;
  *) die "unsupported architecture: $(uname -m)" ;;
esac

CHECKOUT=0
if [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/docker-compose.prod.yml" ]; then
  CHECKOUT=1
fi

[ "$BUILD" -eq 1 ] && [ "$CHECKOUT" -eq 0 ] && die "--build needs a repository checkout"

if [ -z "$RENGINE_HOME" ]; then
  if [ "$(id -u)" -eq 0 ]; then RENGINE_HOME="/opt/rengine"; else RENGINE_HOME="$HOME/rengine"; fi
fi
[ "$CHECKOUT" -eq 1 ] && [ "$RENGINE_HOME" = "$SCRIPT_DIR" ] && die "the install directory cannot be the checkout. Pass another --dir."

CLI="rengine"
[ "$(id -u)" -eq 0 ] && [ -n "${SUDO_USER:-}" ] && CLI="sudo rengine"

ensure_docker() {
  if ! command -v docker >/dev/null 2>&1; then
    say "Docker not found."
    local sudo_cmd=""
    if [ "$(id -u)" -ne 0 ]; then
      command -v sudo >/dev/null 2>&1 || die "installing Docker needs root. Install Docker, then run this script again."
      sudo_cmd="sudo"
    fi
    [ "$INTERACTIVE" -eq 1 ] || die "Docker is not installed. Install Docker Engine and the compose plugin from https://docs.docker.com/engine/install/, then run this script again."
    confirm "Install Docker from get.docker.com now" y || die "install Docker, then run this script again"
    curl -fsSL https://get.docker.com | $sudo_cmd sh
    $sudo_cmd systemctl enable --now docker 2>/dev/null || true
  fi
  docker info >/dev/null 2>&1 || die "docker is not usable from this account. Run as root or add the user to the docker group and sign in again."
  docker compose version >/dev/null 2>&1 || die "the docker compose plugin is missing. Install docker-compose-plugin, then run this script again."
}

MEM_GB=0
CPUS=1
TIER=""
check_resources() {
  # MemTotal rounded to the nearest GB
  MEM_GB=$((($(awk '/MemTotal/ {print $2}' /proc/meminfo) + 524288) / 1048576))
  CPUS="$(nproc 2>/dev/null || echo 1)"
  if [ "$MEM_GB" -lt 4 ] && [ "$FORCE" -eq 0 ]; then
    die "$MEM_GB GB memory found. 4 GB is the minimum, 8 GB is recommended. --force overrides."
  fi
  local swap_gb
  swap_gb=$((($(awk '/SwapTotal/ {print $2}' /proc/meminfo) + 524288) / 1048576))
  if [ "$BUILD" -eq 1 ] && [ $((MEM_GB + swap_gb)) -lt 8 ] && [ "$FORCE" -eq 0 ]; then
    die "$MEM_GB GB memory and $swap_gb GB swap found. --build needs 8 GB of the two together. Add swap, or --force overrides."
  fi
  local parent docker_root dir free_mb
  parent="$(dirname "$RENGINE_HOME")"
  [ -d "$parent" ] || parent="/"
  docker_root="$(docker info -f '{{.DockerRootDir}}' 2>/dev/null || true)"
  for dir in "$parent" "$docker_root"; do
    [ -n "$dir" ] && [ -d "$dir" ] || continue
    free_mb="$(df -Pm "$dir" 2>/dev/null | awk 'NR==2 {print $4}')"
    if [ -n "$free_mb" ] && [ "$free_mb" -lt 10240 ] && [ "$FORCE" -eq 0 ]; then
      die "$((free_mb / 1024)) GB disk free on $dir. 10 GB is the minimum, 25 GB is recommended. --force overrides."
    fi
  done
  if [ "$MEM_GB" -lt 7 ]; then TIER=small
  elif [ "$MEM_GB" -lt 15 ]; then TIER=medium
  else TIER=large; fi
}

# per-tier sizing: postgres, redis and worker slots follow the machine
PG_SHARED_BUFFERS=""; PG_EFFECTIVE_CACHE=""; PG_WORK_MEM=""; PG_MAINT_MEM=""; PG_SHM=""; PG_MAX_WAL=""
PG_AV_WORK_MEM=""; PG_AV_WORKERS=""; PG_AV_COST_LIMIT=""
REDIS_MAXMEMORY=""; CACHE_MAXMEMORY=""; SCAN_SLOTS=""; CONTROL_SLOTS=""; DEFAULT_SLOTS=""; API_WORKERS=""
apply_tier() {
  case "$TIER" in
    small)
      PG_SHARED_BUFFERS=512MB; PG_EFFECTIVE_CACHE=2GB; PG_WORK_MEM=16MB; PG_MAINT_MEM=128MB; PG_SHM=512mb
      PG_MAX_WAL=1GB; PG_AV_WORK_MEM=64MB; PG_AV_WORKERS=3; PG_AV_COST_LIMIT=1000
      REDIS_MAXMEMORY=512mb; CACHE_MAXMEMORY=128mb
      SCAN_SLOTS=8; CONTROL_SLOTS=4; DEFAULT_SLOTS=2; API_WORKERS=2 ;;
    medium)
      PG_SHARED_BUFFERS=1GB; PG_EFFECTIVE_CACHE=4GB; PG_WORK_MEM=32MB; PG_MAINT_MEM=256MB; PG_SHM=1gb
      PG_MAX_WAL=2GB; PG_AV_WORK_MEM=128MB; PG_AV_WORKERS=4; PG_AV_COST_LIMIT=2000
      REDIS_MAXMEMORY=1gb; CACHE_MAXMEMORY=256mb
      SCAN_SLOTS=12; CONTROL_SLOTS=8; DEFAULT_SLOTS=4; API_WORKERS=4 ;;
    *)
      PG_SHARED_BUFFERS=2GB; PG_EFFECTIVE_CACHE=6GB; PG_WORK_MEM=32MB; PG_MAINT_MEM=512MB; PG_SHM=1gb
      PG_MAX_WAL=4GB; PG_AV_WORK_MEM=256MB; PG_AV_WORKERS=5; PG_AV_COST_LIMIT=2000
      REDIS_MAXMEMORY=1gb; CACHE_MAXMEMORY=512mb
      SCAN_SLOTS=16; CONTROL_SLOTS=8; DEFAULT_SLOTS=4; API_WORKERS=4 ;;
  esac
}

IMAGE_TAG=""
resolve_tag() {
  if [ -n "$GIT_TAG" ]; then IMAGE_TAG="${GIT_TAG#v}"; return 0; fi
  if [ "$CHECKOUT" -eq 1 ]; then
    IMAGE_TAG="$(tr -d ' \n' <"$SCRIPT_DIR/VERSION")"
    GIT_TAG="v$IMAGE_TAG"
    return 0
  fi
  GIT_TAG="$(curl -fsSLm 15 "https://api.github.com/repos/$REPO/releases/latest" 2>/dev/null \
    | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p')"
  [ -n "$GIT_TAG" ] || die "GitHub did not answer with the latest release. Pass --tag."
  valid_tag "$GIT_TAG" || die "not a release tag: $GIT_TAG"
  case "$GIT_TAG" in
    v[0-2].*) die "the latest release on GitHub is $GIT_TAG. This installer installs 3.x releases only. Pass --tag with a 3.x release." ;;
  esac
  IMAGE_TAG="${GIT_TAG#v}"
}

SRC_DIR=""
fetch_source() {
  if [ "$CHECKOUT" -eq 1 ]; then SRC_DIR="$SCRIPT_DIR"; return 0; fi
  step "Fetching reNgine $GIT_TAG"
  WORK="$(mktemp -d)"
  curl -fsSL "https://github.com/$REPO/archive/refs/tags/$GIT_TAG.tar.gz" | tar -xz -C "$WORK" \
    || die "could not download $GIT_TAG from GitHub"
  SRC_DIR="$(find "$WORK" -maxdepth 1 -mindepth 1 -type d | head -1)"
  [ -f "$SRC_DIR/docker-compose.prod.yml" ] || die "the $GIT_TAG archive has no docker-compose.prod.yml"
}

# ---------- network ----------

IP_INT=0
ip_int() {
  local IFS=. o
  read -r -a o <<<"$1"
  IP_INT=$(((o[0] << 24) | (o[1] << 16) | (o[2] << 8) | o[3]))
}

# IPv4 networks of docker, ours aside, and of the host routes off docker's bridges
taken_subnets() {
  local ids
  ids="$(docker network ls -q 2>/dev/null || true)"
  if [ -n "$ids" ]; then
    # shellcheck disable=SC2086
    docker network inspect -f '{{.Name}} {{range .IPAM.Config}}{{.Subnet}} {{end}}' $ids 2>/dev/null \
      | awk '$1 != "rengine3_default" {for (i = 2; i <= NF; i++) print "docker", $i}' || true
  fi
  if command -v ip >/dev/null 2>&1; then
    ip -4 route show 2>/dev/null | awk '$1 != "default" {
      dev = ""
      for (i = 2; i < NF; i++) if ($i == "dev") dev = $(i + 1)
      if (dev != "docker0" && dev !~ /^br-/) print "route", $1
    }' || true
  fi
}

IP_MASK=0
cidr_int() {
  local bits=32
  [[ "$1" == */* ]] && bits="${1#*/}"
  ip_int "${1%/*}"
  IP_MASK=$(((0xFFFFFFFF << (32 - bits)) & 0xFFFFFFFF))
}

# the preferred subnet, else the first /24 in 172.29-172.31 clear of docker networks and host routes, else of docker networks alone
pick_subnet() {
  local prefer="${1:-}" kind net bits scope x y kinds=() starts=() masks=() scopes=(all docker)
  [ "$FORCE" -eq 0 ] || scopes=(docker)
  while read -r kind net; do
    [[ "$net" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}(/([0-9]|[12][0-9]|3[0-2]))?$ ]] || continue
    bits=32
    [[ "$net" == */* ]] && bits="${net#*/}"
    [ "$kind" = docker ] || [ "$bits" -ge 8 ] || continue
    cidr_int "$net"
    kinds+=("$kind")
    masks+=("$IP_MASK")
    starts+=($((IP_INT & IP_MASK)))
  done < <(taken_subnets)
  subnet_free() {
    local i shared
    cidr_int "$1"
    for i in "${!starts[@]}"; do
      [ "$2" = all ] || [ "${kinds[i]}" = docker ] || continue
      shared=$((masks[i] & IP_MASK))
      [ $((IP_INT & shared)) -ne $((starts[i] & shared)) ] || return 1
    done
  }
  for scope in "${scopes[@]}"; do
    if [ -n "$prefer" ] && subnet_free "$prefer" "$scope"; then
      DOCKER_SUBNET="$prefer"
      return 0
    fi
    for x in 29 30 31; do
      for ((y = 0; y < 256; y++)); do
        subnet_free "172.$x.$y.0/24" "$scope" || continue
        DOCKER_SUBNET="172.$x.$y.0/24"
        CADDY_ADDR="172.$x.$y.253"
        return 0
      done
    done
  done
  die "every /24 from 172.29.0.0 to 172.31.255.0 overlaps a docker network. Remove unused networks: docker network prune"
}

# the host ports of a ports.yml on stdin
host_ports() { sed -n 's/^ *- "\([0-9.]*:\)\{0,1\}\([0-9][0-9]*\):[0-9]*"$/\2/p'; }

# rootless docker binds a published port from the user's account
check_rootless() {
  [ "$FORCE" -eq 0 ] || return 0
  docker info -f '{{json .SecurityOptions}}' 2>/dev/null | grep -q rootless || return 0
  getcap "$(command -v rootlesskit || true)" 2>/dev/null | grep -q cap_net_bind_service && return 0
  local start port low="" held=" " flag=--ui-port
  start="$(cat "$PORT_START_FILE" 2>/dev/null || true)"
  [[ "$start" =~ ^[0-9]+$ ]] || start=1024
  if [ "$RECONFIGURE" -eq 1 ] && [ -f "$RENGINE_HOME/ports.yml" ]; then
    held=" $(host_ports <"$RENGINE_HOME/ports.yml" | tr '\n' ' ')"
  fi
  for port in $(ports_yml | host_ports); do
    [[ "$held" == *" $port "* ]] && continue
    [ -n "$low" ] && [ "$low" -le "$port" ] || low="$port"
  done
  [ -n "$low" ] && [ "$low" -lt "$start" ] || return 0
  if [ "$MODE" = "domain" ]; then
    die "rootless Docker publishes ports from $start up and Let's Encrypt needs 443 and 80. Set net.ipv4.ip_unprivileged_port_start=80, or pass --ip or --local with --ui-port $start or above. --force overrides."
  fi
  [ "$low" = "$API_PORT" ] && flag=--api-port
  die "rootless Docker publishes ports from $start up and port $low is below it. Pass $flag $start or above, or set net.ipv4.ip_unprivileged_port_start=$low. --force overrides."
}

# ---------- existing install ----------

RECONFIGURE=0
KEEP_SETTINGS=0
KEEP_MODE=0
SECRET_KEY=""; JWT_SECRET_KEY=""; POSTGRES_PASSWORD=""; REDIS_PASSWORD=""; FLOWER_PASSWORD=""
load_existing() {
  local env_file="$RENGINE_HOME/.env"
  [ -f "$env_file" ] || return 0
  grep -q '^COMPOSE_FILE=docker-compose.prod.yml' "$env_file" \
    || die "$RENGINE_HOME holds a .env this installer did not write. Pass an empty directory with --dir."
  [ -z "$ADMIN_USERNAME$ADMIN_EMAIL$ADMIN_PASSWORD" ] \
    || die "admin credentials of an existing install are changed on Profile"
  say ""
  say "An install exists in $RENGINE_HOME."
  if [ -n "$TLS_CERT" ]; then
    # a certificate on an existing install is a reconfigure
    RECONFIGURE=1
  elif [ "$INTERACTIVE" -eq 1 ]; then
    choose "How to continue" "Keep the settings and redeploy" "Reconfigure"
    [ "$CHOICE" -eq 0 ] && KEEP_SETTINGS=1 || RECONFIGURE=1
  elif [ -n "$MODE" ]; then
    # a reachability flag on an existing install is a reconfigure
    RECONFIGURE=1
  else
    KEEP_SETTINGS=1
  fi
  if [ "$KEEP_SETTINGS" -eq 1 ] && { [ -n "$UI_PORT" ] || [ "$API_FLAGGED" -eq 1 ] || [ "$NO_API" -eq 1 ]; }; then
    # a port flag on a kept install is a reconfigure in the stored mode
    KEEP_SETTINGS=0
    RECONFIGURE=1
    KEEP_MODE=1
  fi
  SECRET_KEY="$(env_get SECRET_KEY "$env_file")"
  POSTGRES_PASSWORD="$(env_get POSTGRES_PASSWORD "$env_file")"
  REDIS_PASSWORD="$(env_get REDIS_PASSWORD "$env_file")"
  FLOWER_PASSWORD="$(env_get FLOWER_PASSWORD "$env_file")"
  # a flag wins over the stored value
  [ -n "$ACME_EMAIL" ] || ACME_EMAIL="$(env_get ACME_EMAIL "$env_file")"
}

# reconfigure rewrites the reachability keys
update_env() {
  sed -i \
    -e "s|^PUBLIC_ORIGIN=.*|PUBLIC_ORIGIN=$PUBLIC_ORIGIN|" \
    -e "s|^RENGINE_HOST=.*|RENGINE_HOST=$RENGINE_HOST|" \
    -e "s|^ACME_EMAIL=.*|ACME_EMAIL=$ACME_EMAIL|" \
    -e "s|^CORS_ORIGINS=.*|CORS_ORIGINS=[\"$PUBLIC_ORIGIN\"]|" \
    "$RENGINE_HOME/.env"
  env_set TLS_MODE "$MODE"
}

# a key an older .env lacks is appended
env_set() {
  if grep -q "^$1=" "$RENGINE_HOME/.env"; then
    sed -i "s|^$1=.*|$1=$2|" "$RENGINE_HOME/.env"
  else
    printf '%s=%s\n' "$1" "$2" >>"$RENGINE_HOME/.env"
  fi
}

# a stored TLS_MODE wins over the guess from the origin
kept_reachability() {
  local env_file="$RENGINE_HOME/.env"
  PUBLIC_ORIGIN="$(env_get PUBLIC_ORIGIN "$env_file" || true)"
  RENGINE_HOST="$(env_get RENGINE_HOST "$env_file" || true)"
  API_PORT="$(published_port 8000)"
  UI_PORT="$(published_ui_port)"
  MODE="$(env_get TLS_MODE "$env_file" || true)"
  if [ -z "$MODE" ]; then
    MODE=local
    [ -n "$RENGINE_HOST" ] && MODE=domain
    case "$PUBLIC_ORIGIN" in https://*) [ "$MODE" = "domain" ] || MODE=ip ;; esac
    env_set TLS_MODE "$MODE"
  fi
  if [ "$MODE" = "ip" ] || [ "$MODE" = "cert" ]; then
    SERVER_HOST="${PUBLIC_ORIGIN#https://}"
    SERVER_HOST="${SERVER_HOST%:*}"
    SERVER_IP="$SERVER_HOST"
  fi
}

# the stored reachability under the port flags
kept_mode() {
  local ui="$UI_PORT" api="$API_PORT"
  kept_reachability
  if [ -n "$ui" ] && [ "$MODE" = "domain" ] && [ "$ui" != "443" ]; then
    die "a domain install publishes the UI on 443. Pass --ip or --local with --ui-port to publish another port."
  fi
  [ -z "$ui" ] || UI_PORT="$ui"
  [ "$API_FLAGGED" -eq 0 ] || API_PORT="$api"
}

# a stored subnet moves only while its network does not exist
choose_kept_subnet() {
  SUBNET_MOVED=0
  docker network inspect rengine3_default >/dev/null 2>&1 && return 0
  local stored
  stored="$(env_get DOCKER_SUBNET "$RENGINE_HOME/.env" || true)"
  stored="${stored:-$DOCKER_SUBNET}"
  pick_subnet "$stored"
  [ "$DOCKER_SUBNET" = "$stored" ] || SUBNET_MOVED=1
  return 0
}

save_subnet() {
  [ "${SUBNET_MOVED:-0}" -eq 1 ] || return 0
  say "The docker network moves to $DOCKER_SUBNET."
  env_set DOCKER_SUBNET "$DOCKER_SUBNET"
  env_set CADDY_ADDR "$CADDY_ADDR"
  env_set TRUSTED_PROXIES "$CADDY_ADDR"
}

kept_subnet() {
  choose_kept_subnet
  save_subnet
}

# an install written before api.env kept the administrator in .env
split_api_env() {
  local env_file="$RENGINE_HOME/.env"
  [ -f "$RENGINE_HOME/api.env" ] && return 0
  {
    echo "# written by install.sh $(date -u +%Y-%m-%dT%H:%M:%SZ), read by the api service alone"
    echo ""
    echo "JWT_SECRET_KEY=$(rand_hex 32)"
    grep -E '^ADMIN_(EMAIL|USERNAME|PASSWORD)=' "$env_file" || true
  } | write_private "$RENGINE_HOME/api.env"
  sed -i -E '/^ADMIN_(EMAIL|USERNAME|PASSWORD)=/d; /^# -+ first administrator -+$/d' "$env_file"
}

# ---------- wizard ----------

PUBLIC_ORIGIN=""
GENERATED_PASSWORD=0

ask_mode() {
  [ -n "$MODE" ] && return 0
  [ "$INTERACTIVE" -eq 1 ] || die "no terminal for the guided setup. Download install.sh and run it, or pass --domain, --ip or --local."
  choose "Reachability" \
    "Public domain, HTTPS certificate from Let's Encrypt" \
    "Server address, self-signed certificate" \
    "This machine only, no TLS" \
    "Domain or server address, own certificate"
  case "$CHOICE" in
    0) MODE=domain ;;
    1) MODE=ip ;;
    2) MODE=local ;;
    3) MODE=cert ;;
  esac
}

detect_ip() {
  ip route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -1
}

ask_reachability() {
  case "$MODE" in
    domain)
      RENGINE_HOST="$(printf '%s' "$RENGINE_HOST" | tr '[:upper:]' '[:lower:]')"
      while ! valid_hostname "$RENGINE_HOST"; do
        [ -n "$RENGINE_HOST" ] && say "Not a domain name: $RENGINE_HOST"
        [ "$INTERACTIVE" -eq 1 ] || die "not a domain name: $RENGINE_HOST"
        ask "Domain"
        RENGINE_HOST="$(printf '%s' "$ANSWER" | tr '[:upper:]' '[:lower:]')"
      done
      UI_PORT=443
      PUBLIC_ORIGIN="https://$RENGINE_HOST"
      say "An A record for $RENGINE_HOST must point at this server. Ports 443 and 80 are published on IPv4."
      ;;
    ip)
      if [ -z "$SERVER_IP" ]; then
        ask "Server address" "$(detect_ip)"
        SERVER_IP="$ANSWER"
      fi
      [ -n "$SERVER_IP" ] || die "no server address"
      case "$SERVER_IP" in *:* | *\[*) die "ports are published on IPv4 only. Pass the server's IPv4 address." ;; esac
      valid_ipv4 "$SERVER_IP" || die "not an IPv4 address: $SERVER_IP"
      SERVER_HOST="$SERVER_IP"
      if [ -z "$UI_PORT" ]; then
        ask "UI port" "443"
        UI_PORT="$ANSWER"
      fi
      valid_port "$UI_PORT" || die "not a port: $UI_PORT"
      if [ "$UI_PORT" = "443" ]; then PUBLIC_ORIGIN="https://$SERVER_HOST"; else PUBLIC_ORIGIN="https://$SERVER_HOST:$UI_PORT"; fi
      ;;
    cert)
      if [ -z "$SERVER_HOST" ]; then
        ask "Domain or server address" "$(detect_ip)"
        SERVER_HOST="$ANSWER"
      fi
      SERVER_HOST="$(printf '%s' "$SERVER_HOST" | tr '[:upper:]' '[:lower:]')"
      [ -n "$SERVER_HOST" ] || die "no domain or server address"
      case "$SERVER_HOST" in *:* | *\[*) die "ports are published on IPv4 only. Pass a domain or the server's IPv4 address." ;; esac
      valid_ipv4 "$SERVER_HOST" || valid_hostname "$SERVER_HOST" \
        || die "not a domain name or an IPv4 address: $SERVER_HOST"
      if [ -z "$UI_PORT" ]; then
        ask "UI port" "443"
        UI_PORT="$ANSWER"
      fi
      valid_port "$UI_PORT" || die "not a port: $UI_PORT"
      if [ "$UI_PORT" = "443" ]; then PUBLIC_ORIGIN="https://$SERVER_HOST"; else PUBLIC_ORIGIN="https://$SERVER_HOST:$UI_PORT"; fi
      if [ -z "$TLS_CERT" ] && [ "$KEEP_MODE" -eq 0 ]; then
        ask "Certificate file, PEM, chain included"
        TLS_CERT="$ANSWER"
        [ -n "$TLS_CERT" ] || die "no certificate file"
        TLS_CERT="$(abs_file "$TLS_CERT")"
      fi
      if [ -z "$TLS_KEY" ] && [ "$KEEP_MODE" -eq 0 ]; then
        ask "Private key file, PEM"
        TLS_KEY="$ANSWER"
        [ -n "$TLS_KEY" ] || die "no private key file"
        TLS_KEY="$(abs_file "$TLS_KEY")"
      fi
      ;;
    local)
      if [ -z "$UI_PORT" ]; then
        ask "UI port" "8080"
        UI_PORT="$ANSWER"
      fi
      valid_port "$UI_PORT" || die "not a port: $UI_PORT"
      if [ "$UI_PORT" = "80" ]; then PUBLIC_ORIGIN="http://localhost"; else PUBLIC_ORIGIN="http://localhost:$UI_PORT"; fi
      say "Published on 127.0.0.1 only."
      say "Home uplinks behind CGNAT drop scan connections."
      ;;
  esac

  # a reconfigured instance already holds its own ports
  [ "$RECONFIGURE" -eq 1 ] && [ "$UI_PORT" = "$(published_ui_port)" ] && return 0
  [ "$FORCE" -eq 1 ] && return 0
  port_free "$UI_PORT" || die "port $UI_PORT is in use"
  if [ "$MODE" = "domain" ]; then
    port_free 80 || die "port 80 is in use and Let's Encrypt needs it"
  fi
  if { [ "$MODE" = "ip" ] || [ "$MODE" = "cert" ]; } && [ "$UI_PORT" = "443" ]; then
    port_free 80 || die "port 80 is in use. Pass a UI port other than 443 to skip the redirect listener."
  fi
}

# the rengine CLI that carries the certificate check, from the release being installed
tls_cli() {
  local cli
  for cli in "${SRC_DIR:+$SRC_DIR/deploy/rengine}" "$RENGINE_HOME/bin/rengine"; do
    [ -n "$cli" ] && grep -q '^tls_install()' "$cli" 2>/dev/null && { printf '%s' "$cli"; return 0; }
  done
  return 1
}

check_certificate() {
  [ "$MODE" = "cert" ] && [ -n "$TLS_CERT" ] || return 0
  if [ -z "$SRC_DIR" ] && [ "$RECONFIGURE" -eq 1 ]; then
    if [ "$CHECKOUT" -eq 1 ]; then SRC_DIR="$SCRIPT_DIR"; elif [ -n "$GIT_TAG" ]; then fetch_source; fi
  fi
  if ! TLS_CLI="$(tls_cli)"; then
    [ "$RECONFIGURE" -eq 1 ] \
      && die "the installed release has no own certificate mode. Run $CLI update, or pass --tag with a later release."
    die "$GIT_TAG has no own certificate mode. Pass --tag with a later release."
  fi
  step "Checking the certificate"
  bash "$TLS_CLI" tls check "$TLS_CERT" "$TLS_KEY" "$SERVER_HOST"
}

install_certificate() {
  [ "$MODE" = "cert" ] && [ -n "$TLS_CERT" ] || return 0
  bash "$TLS_CLI" tls install "$TLS_CERT" "$TLS_KEY" "$RENGINE_HOME"
}

tls_dir() { [ -d "$RENGINE_HOME/tls" ] || install -d -m 700 "$RENGINE_HOME/tls"; }

ask_api() {
  if [ "$NO_API" -eq 1 ]; then
    API_PORT=""
    return 0
  fi
  if [ -n "$API_PORT" ]; then
    valid_port "$API_PORT" || die "not a port: $API_PORT"
    if [ "$RECONFIGURE" -eq 1 ] && [ "$API_FLAGGED" -eq 0 ] && [ "$KEEP_MODE" -eq 0 ] && [ "$INTERACTIVE" -eq 1 ]; then
      confirm "Keep the API published on 127.0.0.1:$API_PORT" y || API_PORT=""
    fi
    return 0
  fi
  [ "$INTERACTIVE" -eq 1 ] && [ "$KEEP_MODE" -eq 0 ] || return 0
  say ""
  say "The interface, agents and connectors reach the API at $PUBLIC_ORIGIN/api."
  if confirm "Also publish the API over plain HTTP on 127.0.0.1" n; then
    ask "API port on 127.0.0.1" "8000"
    API_PORT="$ANSWER"
    valid_port "$API_PORT" || die "not a port: $API_PORT"
    if [ "$RECONFIGURE" -eq 0 ] && [ "$FORCE" -eq 0 ]; then
      port_free "$API_PORT" || die "port $API_PORT is in use"
    fi
  fi
}

ask_admin() {
  if [ -z "$ADMIN_USERNAME" ]; then
    ask "Admin username" "rengine"
    ADMIN_USERNAME="$ANSWER"
  fi
  if [ -z "$ADMIN_EMAIL" ]; then
    local def="admin@rengine.local"
    [ "$MODE" = "domain" ] && def="admin@$RENGINE_HOST"
    ask "Admin email" "$def"
    ADMIN_EMAIL="$ANSWER"
  fi
  local problem
  if [ -n "$ADMIN_PASSWORD" ]; then
    problem="$(password_problem "$ADMIN_PASSWORD")"
    [ -z "$problem" ] || die "$problem"
    return 0
  fi
  while [ "$INTERACTIVE" -eq 1 ]; do
    ask_secret "Admin password, empty generates one"
    [ -n "$ANSWER" ] || break
    problem="$(password_problem "$ANSWER")"
    if [ -n "$problem" ]; then
      say "${problem^}"
      continue
    fi
    ADMIN_PASSWORD="$ANSWER"
    ask_secret "Admin password again"
    [ "$ANSWER" = "$ADMIN_PASSWORD" ] && return 0
    say "The passwords do not match."
    ADMIN_PASSWORD=""
  done
  ADMIN_PASSWORD="$(rand_hex 9)"
  GENERATED_PASSWORD=1
}

password_problem() {
  if ! [[ "$1" =~ ^[A-Za-z0-9@._%+=:,^~/-]+$ ]]; then
    echo "the admin password accepts letters, digits and @._%+=:,^~/- only."
  elif [ "${#1}" -lt "$MIN_PASSWORD_LENGTH" ]; then
    echo "the admin password needs at least $MIN_PASSWORD_LENGTH characters."
  elif [ "$1" = "$ADMIN_USERNAME" ]; then
    echo "the admin password is the username."
  fi
}

# ---------- files ----------

write_caddyfile() {
  local email_line=""
  [ -n "$ACME_EMAIL" ] && email_line="	email $ACME_EMAIL"
  local headers
  headers="$(
    cat <<'EOF'
(headers) {
	header {
		?Content-Security-Policy "frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'"
		X-Frame-Options DENY
		X-Content-Type-Options nosniff
		Referrer-Policy same-origin
		-Server
	}
}
EOF
  )"
  case "$MODE" in
    domain)
      cat >"$RENGINE_HOME/Caddyfile" <<EOF
{
	admin off
$email_line
}

$headers

$RENGINE_HOST {
	import headers
	header Strict-Transport-Security "max-age=31536000"
	encode zstd gzip

	handle /api/* {
		request_body {
			max_size 128MB
		}
		reverse_proxy api:8000 {
			flush_interval -1
		}
	}

	handle {
		reverse_proxy frontend:3000
	}
}
EOF
      ;;
    ip)
      cat >"$RENGINE_HOME/Caddyfile" <<EOF
{
	admin off
	default_sni $SERVER_IP
}

$headers

https://$SERVER_HOST {
	import headers
	tls internal
	encode zstd gzip

	handle /api/* {
		request_body {
			max_size 128MB
		}
		reverse_proxy api:8000 {
			flush_interval -1
		}
	}

	handle {
		reverse_proxy frontend:3000
	}
}

http://:80 {
	import headers
	redir https://{host}{uri}
}
EOF
      ;;
    cert)
      local hsts="" redirect=""
      valid_ipv4 "$SERVER_HOST" || hsts='	header Strict-Transport-Security "max-age=31536000"'
      if [ "$UI_PORT" = "443" ]; then
        redirect="$(
          cat <<'EOF'
http://:80 {
	import headers
	redir https://{host}{uri}
}
EOF
        )"
      fi
      cat >"$RENGINE_HOME/Caddyfile" <<EOF
{
	admin off
	auto_https off
	default_sni $SERVER_HOST
}

$headers

https://$SERVER_HOST {
	import headers
$hsts
	tls /etc/caddy/tls/cert.pem /etc/caddy/tls/key.pem
	encode zstd gzip

	handle /api/* {
		request_body {
			max_size 128MB
		}
		reverse_proxy api:8000 {
			flush_interval -1
		}
	}

	handle {
		reverse_proxy frontend:3000
	}
}

$redirect
EOF
      ;;
    local)
      cat >"$RENGINE_HOME/Caddyfile" <<EOF
{
	admin off
	auto_https off
}

$headers

http://:80 {
	import headers
	encode zstd gzip

	handle /api/* {
		request_body {
			max_size 128MB
		}
		reverse_proxy api:8000 {
			flush_interval -1
		}
	}

	handle {
		reverse_proxy frontend:3000
	}
}
EOF
      ;;
  esac
  chmod 644 "$RENGINE_HOME/Caddyfile"
}

ports_yml() {
  echo "# written by install.sh; every published port is decided here"
  echo "services:"
  echo "  caddy:"
  echo "    ports:"
  case "$MODE" in
    domain)
      echo "      - \"0.0.0.0:443:443\""
      echo "      - \"0.0.0.0:80:80\""
      ;;
    ip | cert)
      echo "      - \"0.0.0.0:$UI_PORT:443\""
      [ "$UI_PORT" = "443" ] && echo "      - \"0.0.0.0:80:80\""
      ;;
    local)
      echo "      - \"127.0.0.1:$UI_PORT:80\""
      ;;
  esac
  if [ -n "$API_PORT" ]; then
    echo "  api:"
    echo "    ports:"
    echo "      - \"127.0.0.1:$API_PORT:8000\""
  fi
  return 0
}

write_ports() { ports_yml >"$RENGINE_HOME/ports.yml"; }

write_env() {
  local cors="[\"$PUBLIC_ORIGIN\"]"
  local src=""
  [ "$BUILD" -eq 1 ] && src="$SCRIPT_DIR"
  write_private "$RENGINE_HOME/.env.tmp" <<EOF
# written by install.sh $(date -u +%Y-%m-%dT%H:%M:%SZ)

COMPOSE_PROJECT_NAME=rengine3
COMPOSE_FILE=docker-compose.prod.yml:ports.yml
RENGINE_IMAGE=$IMAGE_PREFIX
RENGINE_TAG=$IMAGE_TAG
RENGINE_SRC=$src
PUBLIC_ORIGIN=$PUBLIC_ORIGIN
RENGINE_HOST=$RENGINE_HOST
ACME_EMAIL=$ACME_EMAIL
TLS_MODE=$MODE
DOCKER_SUBNET=$DOCKER_SUBNET
CADDY_ADDR=$CADDY_ADDR

# ---------- application ----------
DEBUG=false
LOG_LEVEL=INFO
SQL_ECHO=false

# ---------- database ----------
POSTGRES_HOST=db
POSTGRES_PORT=5432
POSTGRES_USER=rengine
POSTGRES_PASSWORD=$POSTGRES_PASSWORD
POSTGRES_DB=rengine

POSTGRES_SHARED_BUFFERS=$PG_SHARED_BUFFERS
POSTGRES_EFFECTIVE_CACHE_SIZE=$PG_EFFECTIVE_CACHE
POSTGRES_WORK_MEM=$PG_WORK_MEM
POSTGRES_MAINTENANCE_WORK_MEM=$PG_MAINT_MEM
POSTGRES_AUTOVACUUM_WORK_MEM=$PG_AV_WORK_MEM
POSTGRES_AUTOVACUUM_WORKERS=$PG_AV_WORKERS
POSTGRES_AUTOVACUUM_COST_LIMIT=$PG_AV_COST_LIMIT
POSTGRES_STATISTICS_TARGET=100
POSTGRES_MAX_CONNECTIONS=250
POSTGRES_LOG_MIN_DURATION=2000
POSTGRES_MAX_WAL_SIZE=$PG_MAX_WAL
POSTGRES_SHM_SIZE=$PG_SHM

# ---------- connection pools, per api process ----------
DB_POOL_SIZE=5
DB_MAX_OVERFLOW=10
DB_POOL_TIMEOUT=10
DB_POOL_RECYCLE=1800
DB_IDLE_TX_TIMEOUT=120

WORKER_DB_POOL_SIZE=2
WORKER_DB_MAX_OVERFLOW=3
WORKER_DB_POOL_TIMEOUT=30
WORKER_DB_LOCK_TIMEOUT=30

# ---------- redis ----------
REDIS_HOST=redis
REDIS_PORT=6379
REDIS_DB=0
REDIS_PASSWORD=$REDIS_PASSWORD
REDIS_MAXMEMORY=$REDIS_MAXMEMORY
REDIS_CACHE_HOST=cache
REDIS_CACHE_PORT=6379
REDIS_CACHE_MAXMEMORY=$CACHE_MAXMEMORY

# ---------- celery ----------
CELERY_SCAN_CONCURRENCY=$SCAN_SLOTS
CELERY_CONTROL_CONCURRENCY=$CONTROL_SLOTS
CELERY_DEFAULT_CONCURRENCY=$DEFAULT_SLOTS
TASK_SOFT_TIME_LIMIT=21600
TASK_HARD_TIME_LIMIT=28800

# ---------- api ----------
SECRET_KEY=$SECRET_KEY
CORS_ORIGINS=$cors
API_RELOAD=false
API_WORKERS=$API_WORKERS
GLOBAL_RATE_LIMIT_PER_MINUTE=600
TRUSTED_PROXIES=$CADDY_ADDR

# ---------- flower, debug profile only ----------
FLOWER_USER=admin
FLOWER_PASSWORD=$FLOWER_PASSWORD

# ---------- outbound calls that are not scan traffic ----------
EGRESS_PROXY_URL=
EGRESS_TIMEOUT=30
EOF
  write_private "$RENGINE_HOME/api.env.tmp" <<EOF
# written by install.sh $(date -u +%Y-%m-%dT%H:%M:%SZ), read by the api service alone

# ---------- sessions ----------
JWT_SECRET_KEY=$JWT_SECRET_KEY

# ---------- first administrator ----------
ADMIN_EMAIL=$ADMIN_EMAIL
ADMIN_USERNAME=$ADMIN_USERNAME
ADMIN_PASSWORD=$ADMIN_PASSWORD
EOF
  mv "$RENGINE_HOME/.env.tmp" "$RENGINE_HOME/.env"
  mv "$RENGINE_HOME/api.env.tmp" "$RENGINE_HOME/api.env"
}

write_files() {
  step "Writing $RENGINE_HOME"
  mkdir -p "$RENGINE_HOME/scan_media" "$RENGINE_HOME/backups"
  chmod 700 "$RENGINE_HOME/backups"
  copy_release
  [ -z "$SECRET_KEY" ] && SECRET_KEY="$(rand_hex 32)"
  [ -z "$JWT_SECRET_KEY" ] && JWT_SECRET_KEY="$(rand_hex 32)"
  [ -z "$POSTGRES_PASSWORD" ] && POSTGRES_PASSWORD="$(rand_hex 16)"
  [ -z "$REDIS_PASSWORD" ] && REDIS_PASSWORD="$(rand_hex 16)"
  [ -z "$FLOWER_PASSWORD" ] && FLOWER_PASSWORD="$(rand_hex 12)"
  write_env
  tls_dir
  write_caddyfile
  write_ports
  link_cli
}

copy_release() {
  mkdir -p "$RENGINE_HOME/scripts" "$RENGINE_HOME/bin" "$RENGINE_HOME/deploy"
  cp "$SRC_DIR/docker-compose.prod.yml" "$RENGINE_HOME/"
  install -m 644 "$SRC_DIR/deploy/seccomp-chromium.json" "$RENGINE_HOME/deploy/seccomp-chromium.json"
  install -m 755 "$SRC_DIR/scripts/backup.sh" "$RENGINE_HOME/scripts/backup.sh"
  install -m 755 "$SRC_DIR/deploy/rengine" "$RENGINE_HOME/bin/rengine"
}

link_cli() {
  local cli="$RENGINE_HOME/bin/rengine"
  if [ -w /usr/local/bin ] || [ "$(id -u)" -eq 0 ]; then
    ln -sf "$cli" /usr/local/bin/rengine
  elif [ -d "$HOME/.local/bin" ]; then
    ln -sf "$cli" "$HOME/.local/bin/rengine"
  else
    say "Add to PATH for the rengine command: $cli"
  fi
}

# the release a kept install moves to, applied once its images are in
STAGED=0
KEPT_TAG=""
NEXT_COMPOSE=docker-compose.prod.yml
NEXT_SRC=""
refresh_keep() {
  local before stored
  before="$(env_get RENGINE_TAG "$RENGINE_HOME/.env")"
  KEPT_TAG="$before"
  IMAGE_TAG="$before"
  stored="$(env_get RENGINE_IMAGE "$RENGINE_HOME/.env" || true)"
  [ "$IMAGE_FLAGGED" -eq 1 ] || [ -z "$stored" ] || IMAGE_PREFIX="$stored"
  NEXT_SRC="$(env_get RENGINE_SRC "$RENGINE_HOME/.env" || true)"
  if [ "$CHECKOUT" -eq 1 ]; then
    resolve_tag
    SRC_DIR="$SCRIPT_DIR"
  elif [ -n "$GIT_TAG" ]; then
    IMAGE_TAG="${GIT_TAG#v}"
    [ -n "$SRC_DIR" ] || fetch_source
  else
    [ "$IMAGE_FLAGGED" -eq 0 ] || STAGED=1
    return 0
  fi
  NEXT_COMPOSE=docker-compose.prod.yml.new
  cp "$SRC_DIR/docker-compose.prod.yml" "$RENGINE_HOME/$NEXT_COMPOSE"
  if [ "$BUILD" -eq 1 ]; then NEXT_SRC="$SCRIPT_DIR"; else NEXT_SRC=""; fi
  STAGED=1
  if [ "$BUILD" -eq 1 ] || [ "$IMAGE_TAG" != "$before" ]; then UPGRADE=1; fi
  return 0
}

# docker compose on the staged release
next_compose() {
  if [ "$STAGED" -eq 0 ]; then
    docker compose "$@"
    return
  fi
  RENGINE_IMAGE="$IMAGE_PREFIX" RENGINE_TAG="$IMAGE_TAG" RENGINE_SRC="$NEXT_SRC" \
    docker compose -f "$NEXT_COMPOSE" -f ports.yml "$@"
}

apply_release() {
  [ "$STAGED" -eq 1 ] || return 0
  if [ "$NEXT_COMPOSE" != "docker-compose.prod.yml" ]; then
    copy_release
    rm -f "$RENGINE_HOME/$NEXT_COMPOSE"
  fi
  env_set RENGINE_IMAGE "$IMAGE_PREFIX"
  env_set RENGINE_TAG "$IMAGE_TAG"
  env_set RENGINE_SRC "$NEXT_SRC"
  STAGED=0
}

discard_release() {
  [ "$STAGED" -eq 1 ] || return 0
  [ "$NEXT_COMPOSE" = "docker-compose.prod.yml" ] || rm -f "$RENGINE_HOME/$NEXT_COMPOSE"
  STAGED=0
}

# ---------- deploy ----------

check_collisions() {
  docker compose ls -q 2>/dev/null | grep -qx rengine3 \
    && die "a docker compose project named rengine3 is already running. Stop it, then run this script again."
  docker volume inspect rengine3_postgres_data >/dev/null 2>&1 \
    && die "a rengine3_postgres_data volume exists from an earlier install. Restore it with rengine restore, or remove it: docker volume rm rengine3_postgres_data"
  return 0
}

pull_failed() {
  local stays=""
  [ "$STAGED" -eq 0 ] || stays=" The install stays on $KEPT_TAG."
  discard_release
  if docker manifest inspect "$IMAGE_PREFIX-api:$IMAGE_TAG" >/dev/null 2>&1; then
    die "the image pull failed.$stays Check the network and the free disk space, then run this script again."
  fi
  die "no images for release $IMAGE_TAG at $IMAGE_PREFIX.$stays Check the tag and the network, or pass --tag with an earlier release."
}

SNAPSHOT=""
# database snapshot, then every service that holds a database connection stopped
quiesce() {
  if [ "$NO_BACKUP" -eq 0 ] && docker volume inspect rengine3_postgres_data >/dev/null 2>&1; then
    docker compose up -d --wait db >/dev/null 2>&1 \
      || { discard_release; die "the database did not start for the snapshot. Check: $CLI logs db, or pass --no-backup."; }
    step "Saving a database snapshot"
    scripts/backup.sh snapshot "$RENGINE_HOME/backups" \
      || { discard_release; die "the database snapshot was not written. Free disk space, or pass --no-backup."; }
    SNAPSHOT="$(find "$RENGINE_HOME/backups" -maxdepth 1 -name 'rengine-*-db.tar*' -printf '%T@ %p\n' \
      | sort -rn | head -1 | cut -d' ' -f2-)"
  fi
  docker compose stop api worker-default worker-scans worker-control worker-beat channels ct-stream \
    >/dev/null 2>&1 || true
}

# the way back from an upgrade whose start failed
start_failed() {
  [ "$UPGRADE" -eq 1 ] || die "the stack did not start. Check the output above and the logs: $CLI logs"
  if [ -n "$KEPT_TAG" ] && [ "$KEPT_TAG" != "$IMAGE_TAG" ]; then
    if [ -n "$NEXT_SRC" ]; then
      printf 'To return to %s: check out v%s, then run install.sh --build --no-backup\n' "$KEPT_TAG" "$KEPT_TAG" >&2
    else
      printf 'To return to %s: %s update v%s --no-backup\n' "$KEPT_TAG" "$CLI" "$KEPT_TAG" >&2
    fi
  fi
  [ -z "$SNAPSHOT" ] || printf 'The database before the update: %s restore %s\n' "$CLI" "$SNAPSHOT" >&2
  die "the update to $IMAGE_TAG did not complete. Check the logs: $CLI logs migrate"
}

WORKERS_STOPPED=0
build_failed() {
  discard_release
  [ "$WORKERS_STOPPED" -eq 0 ] || docker compose start "${WORKER_SERVICES[@]}" >/dev/null 2>&1 || true
  die "the $1 image build failed. The output above names the step."
}

clear_build_cache() {
  step "Clearing the build cache"
  docker builder prune -f 2>/dev/null | tail -n 1 || true
}

deploy() {
  cd "$RENGINE_HOME"
  if [ "$BUILD" -eq 1 ]; then
    local svc
    if [ "$UPGRADE" -eq 1 ] && [ "$MEM_GB" -lt "$BUILD_ALONE_BELOW_GB" ]; then
      step "Stopping the workers for the build"
      docker compose stop "${WORKER_SERVICES[@]}" >/dev/null 2>&1 || true
      WORKERS_STOPPED=1
    fi
    for svc in "${BUILT_SERVICES[@]}"; do
      step "Building the $svc image"
      next_compose build "$svc" || build_failed "$svc"
    done
  else
    step "Pulling images"
    next_compose pull || pull_failed
  fi
  [ "$UPGRADE" -eq 1 ] && quiesce
  apply_release
  step "Starting"
  docker compose up -d --remove-orphans || start_failed
  if [ "$BUILD" -eq 1 ]; then clear_build_cache; fi
  if [ "$KEEP_SETTINGS" -eq 1 ] || [ "$RECONFIGURE" -eq 1 ]; then recreate_caddy; fi
}

initial_password() {
  [ -n "$(env_get ADMIN_PASSWORD "$RENGINE_HOME/api.env")" ] || return 0
  say "$1The initial password for $(env_get ADMIN_USERNAME "$RENGINE_HOME/api.env") is stored in $RENGINE_HOME/api.env."
  say "$1It is not updated when the password changes."
}

recreate_caddy() {
  cd "$RENGINE_HOME"
  [ -n "$(docker compose ps --status running -q caddy 2>/dev/null)" ] || return 0
  docker compose up -d --force-recreate --no-deps caddy || die "caddy did not start. Check the logs: $CLI logs caddy"
}

wait_healthy() {
  local url="$PUBLIC_ORIGIN/api/v1/health/health" tries=0
  local -a extra=()
  # probe this machine's caddy, wherever the name points
  [ "$MODE" != "local" ] && extra=(--connect-to "::127.0.0.1:")
  printf 'Waiting for the API'
  while [ "$tries" -lt 90 ]; do
    if curl -ksfm 5 "${extra[@]}" "$url" >/dev/null 2>&1; then
      printf '\n'
      return 0
    fi
    printf '.'
    sleep 2
    tries=$((tries + 1))
  done
  printf '\n'
  say "The API did not respond within three minutes. Check the logs: $CLI logs api"
  [ "$MODE" = "domain" ] && say "For a domain, DNS must point here and port 80 must be reachable from the internet."
  if [ "$GENERATED_PASSWORD" -eq 1 ]; then
    say "Sign in at $PUBLIC_ORIGIN once the API answers. Username $ADMIN_USERNAME, password $ADMIN_PASSWORD. Stored in $RENGINE_HOME/api.env."
  elif [ "$KEEP_SETTINGS" -eq 1 ] || [ "$RECONFIGURE" -eq 1 ]; then
    initial_password ""
  fi
  exit 1
}

summary() {
  say ""
  say "${BOLD}reNgine is running.${RESET}"
  say ""
  say "  URL       $PUBLIC_ORIGIN"
  if [ "$KEEP_SETTINGS" -eq 1 ] || [ "$RECONFIGURE" -eq 1 ]; then
    say "  Sign in   admin credentials unchanged"
    initial_password "            "
  else
    say "  Username  $ADMIN_USERNAME"
    if [ "$GENERATED_PASSWORD" -eq 1 ]; then
      say "  Password  $ADMIN_PASSWORD"
      say "            Stored in $RENGINE_HOME/api.env. Change it on Profile."
    fi
  fi
  [ "$MODE" = "ip" ] && say "  The certificate is self-signed. The browser shows a warning for it."
  if [ "$MODE" = "cert" ]; then
    local expiry
    expiry="$("$RENGINE_HOME/bin/rengine" tls expiry 2>/dev/null)" || true
    [ -n "$expiry" ] && say "  TLS       $expiry Replace it with $CLI tls set <cert> <key>"
  fi
  [ -n "$API_PORT" ] && say "  API       http://127.0.0.1:$API_PORT"
  say ""
  local src
  src="$(env_get RENGINE_SRC "$RENGINE_HOME/.env" || true)"
  if [ -n "$src" ]; then
    say "  Manage    $CLI status, $CLI logs, $CLI backup"
    say "  Update    cd $src && git pull && ${CLI%rengine}bash install.sh --build"
  else
    say "  Manage    $CLI status, $CLI logs, $CLI update, $CLI backup"
  fi
  say "  Files     $RENGINE_HOME"
  if [ "$KEEP_SETTINGS" -eq 0 ] && [ "$RECONFIGURE" -eq 0 ]; then
    say ""
    say "Setup continues in the browser after the first sign-in."
  fi
}

# ---------- main ----------

main() {
  say ""
  say "${BOLD}reNgine installer${RESET}"

  ensure_docker
  check_resources
  apply_tier
  load_existing
  if [ "$KEEP_SETTINGS" -eq 0 ] && [ "$RECONFIGURE" -eq 0 ]; then
    check_collisions
  fi

  if [ "$KEEP_SETTINGS" -eq 1 ] || [ "$RECONFIGURE" -eq 1 ]; then
    split_api_env
  fi

  if [ "$KEEP_SETTINGS" -eq 1 ]; then
    kept_reachability
    kept_subnet
    write_caddyfile
    [ -n "$UI_PORT" ] && write_ports
    refresh_keep
    tls_dir
    link_cli
    if [ "$NO_START" -eq 1 ]; then
      apply_release
      recreate_caddy
      say "Configuration kept."
      return 0
    fi
    deploy
    wait_healthy
    summary
    return 0
  fi

  [ "$KEEP_MODE" -eq 0 ] || kept_mode
  if [ "$RECONFIGURE" -eq 1 ] && [ -z "$API_PORT" ] && [ "$NO_API" -eq 0 ]; then
    API_PORT="$(published_port 8000)"
  fi
  if [ "$RECONFIGURE" -eq 1 ] && [ -z "$UI_PORT" ] && [ "$MODE" != "domain" ]; then
    UI_PORT="$(published_ui_port)"
  fi

  ask_mode
  ask_reachability
  ask_api
  check_rootless
  [ "$RECONFIGURE" -eq 1 ] || ask_admin

  if [ "$RECONFIGURE" -eq 1 ]; then
    choose_kept_subnet
    check_certificate
    install_certificate
    save_subnet
    update_env
    tls_dir
    write_caddyfile
    write_ports
    refresh_keep
    link_cli
  else
    say ""
    say "Sized for $MEM_GB GB memory and $CPUS CPUs: $SCAN_SLOTS scan slots, $PG_SHARED_BUFFERS Postgres buffers."
    pick_subnet
    resolve_tag
    fetch_source
    check_certificate
    install_certificate
    write_files
  fi

  if [ "$NO_START" -eq 1 ]; then
    [ "$RECONFIGURE" -eq 0 ] || { apply_release; recreate_caddy; }
    say ""
    say "Configuration written. Start with: $CLI start"
    return 0
  fi

  deploy
  wait_healthy
  summary
}

main
