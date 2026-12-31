#!/usr/bin/env bash
# Bootstrap a Linux server. Prints the plan unless --apply is given.
set -euo pipefail

ADMIN_USER="ops"
SSH_KEY_FILE=""
SSH_PUBLIC_KEY=""
TIMEZONE="Asia/Shanghai"
SWAP_GB="2"
SSH_PORT="22"
OPEN_PORTS_RAW="80,443"
PACKAGES_RAW="curl ca-certificates git jq htop vim python3 sudo"
DISABLE_PASSWORD_SSH=0
ENABLE_FIREWALL=0
UPGRADE=0
APPLY=0
PKG_MANAGER=""
OPEN_PORTS=()
PACKAGES=()

usage() {
    cat <<'EOF'
Usage: server_init.sh [options]

Bootstrap a Linux server. Without --apply the planned commands are printed
and nothing is changed.

Options:
  --apply                    Execute the plan (must run as root).
  --admin-user USER          Admin account to create or update (default: ops).
  --ssh-key-file FILE        OpenSSH public key to install for the admin user.
  --disable-password-ssh     Disable SSH password login; requires --ssh-key-file.
  --timezone TZ              Timezone to set (default: Asia/Shanghai).
  --swap-gb N                Swap size in GiB; 0 disables swap setup (default: 2).
  --ssh-port PORT            SSH port to allow through the firewall (default: 22).
  --open-ports LIST          Extra comma-separated TCP ports to allow (default: 80,443).
  --packages LIST            Space-separated packages to install
                             (default: curl ca-certificates git jq htop vim python3 sudo).
  --enable-firewall          Configure ufw (Debian/Ubuntu) or firewalld (RHEL family).
  --upgrade                  Upgrade installed packages before installing the list.
  -h, --help                 Show this help.
EOF
}

die() {
    printf 'ERROR %s\n' "$*" >&2
    exit 2
}

require_value() {
    if [[ $# -lt 2 || -z $2 ]]; then
        die "$1 requires a value"
    fi
}

log() {
    printf '%s\n' "$*"
}

run_cmd() {
    if [[ $APPLY -eq 1 ]]; then
        printf '+'
        printf ' %q' "$@"
        printf '\n'
        "$@"
    else
        printf 'DRY-RUN:'
        printf ' %q' "$@"
        printf '\n'
    fi
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --apply) APPLY=1 ;;
        --admin-user) require_value "$@"; ADMIN_USER=$2; shift ;;
        --ssh-key-file) require_value "$@"; SSH_KEY_FILE=$2; shift ;;
        --disable-password-ssh) DISABLE_PASSWORD_SSH=1 ;;
        --timezone) require_value "$@"; TIMEZONE=$2; shift ;;
        --swap-gb) require_value "$@"; SWAP_GB=$2; shift ;;
        --ssh-port) require_value "$@"; SSH_PORT=$2; shift ;;
        --open-ports) require_value "$@"; OPEN_PORTS_RAW=$2; shift ;;
        --packages) require_value "$@"; PACKAGES_RAW=$2; shift ;;
        --enable-firewall) ENABLE_FIREWALL=1 ;;
        --upgrade) UPGRADE=1 ;;
        -h|--help) usage; exit 0 ;;
        *) die "unknown option: $1 (see --help)" ;;
    esac
    shift
done

if [[ ! $ADMIN_USER =~ ^[a-z_][a-z0-9_-]*$ ]]; then
    die "invalid --admin-user: $ADMIN_USER"
fi
if [[ ! $SWAP_GB =~ ^[0-9]+$ ]]; then
    die "--swap-gb must be a nonnegative integer"
fi
if [[ ! $SSH_PORT =~ ^[0-9]+$ ]] || (( SSH_PORT < 1 || SSH_PORT > 65535 )); then
    die "--ssh-port must be between 1 and 65535"
fi
if [[ -z $TIMEZONE || $TIMEZONE == /* || $TIMEZONE == *..* || ! -f /usr/share/zoneinfo/$TIMEZONE ]]; then
    die "unknown --timezone: $TIMEZONE"
fi
if (( DISABLE_PASSWORD_SSH == 1 )) && [[ -z $SSH_KEY_FILE ]]; then
    die "--disable-password-ssh requires --ssh-key-file"
fi
if (( APPLY == 1 && EUID != 0 )); then
    die "--apply must run as root (use sudo)"
fi

parse_open_ports() {
    local raw=${1// /}
    local port
    local -a parts
    OPEN_PORTS=()
    if [[ -z $raw ]]; then
        return 0
    fi
    IFS=',' read -r -a parts <<< "$raw" || true
    for port in "${parts[@]}"; do
        if [[ ! $port =~ ^[0-9]+$ ]] || (( port < 1 || port > 65535 )); then
            die "invalid port in --open-ports: ${port:-<empty>}"
        fi
        OPEN_PORTS+=("$port")
    done
}

parse_packages() {
    local pkg
    PACKAGES=()
    read -r -a PACKAGES <<< "$PACKAGES_RAW" || true
    if (( ${#PACKAGES[@]} == 0 )); then
        die "--packages must list at least one package"
    fi
    for pkg in "${PACKAGES[@]}"; do
        if [[ ! $pkg =~ ^[A-Za-z0-9][A-Za-z0-9.+_-]*$ ]]; then
            die "invalid package name: $pkg"
        fi
    done
}

validate_ssh_key() {
    if [[ -z $SSH_KEY_FILE ]]; then
        return 0
    fi
    if [[ ! -f $SSH_KEY_FILE || ! -r $SSH_KEY_FILE ]]; then
        die "--ssh-key-file is not a readable file: $SSH_KEY_FILE"
    fi
    local content
    content=$(tr -d '\r' < "$SSH_KEY_FILE" | sed '/^[[:space:]]*$/d')
    if [[ -z $content ]]; then
        die "--ssh-key-file is empty: $SSH_KEY_FILE"
    fi
    if (( $(printf '%s\n' "$content" | wc -l | tr -d ' ') != 1 )); then
        die "--ssh-key-file must contain exactly one public key"
    fi
    if [[ $content == *"PRIVATE KEY"* ]]; then
        die "--ssh-key-file must be an OpenSSH public key, not a private key"
    fi
    if [[ $content != ssh-* && $content != ecdsa-* && $content != sk-* ]]; then
        die "--ssh-key-file must be an OpenSSH public key"
    fi
    SSH_PUBLIC_KEY=$content
}

parse_open_ports "$OPEN_PORTS_RAW"
parse_packages
validate_ssh_key

detect_os() {
    local id=""
    local like=""
    local line=""
    local word
    if [[ -r /etc/os-release ]]; then
        while IFS= read -r line; do
            case "$line" in
                ID=*) id=${line#ID=} ;;
                ID_LIKE=*) like=${line#ID_LIKE=} ;;
            esac
        done < /etc/os-release
        id=${id//\"/}
        id=${id//\'/}
        like=${like//\"/}
        like=${like//\'/}
    fi
    for word in $id $like; do
        case "$word" in
            debian|ubuntu|linuxmint)
                PKG_MANAGER="apt"
                return 0
                ;;
            rhel|centos|fedora|rocky|almalinux|ol)
                PKG_MANAGER="dnf"
                if ! command -v dnf >/dev/null 2>&1; then
                    PKG_MANAGER="yum"
                fi
                return 0
                ;;
        esac
    done
    die "unsupported OS release (ID='$id', ID_LIKE='$like')"
}

ensure_file() {
    local path=$1
    local content=$2
    local mode=$3
    if [[ $APPLY -eq 1 ]]; then
        if [[ -f $path ]] && [[ $(cat "$path") == "$content" ]] && [[ $(stat -c %a "$path") == "${mode#0}" ]]; then
            log "unchanged: $path"
            return 0
        fi
        mkdir -p "$(dirname "$path")"
        printf '%s\n' "$content" > "$path"
        chmod "$mode" "$path"
        log "wrote: $path"
    else
        log "would write: $path (mode $mode)"
        printf '%s\n' "$content" | sed 's/^/    /'
    fi
}

install_packages() {
    if [[ $PKG_MANAGER == apt ]]; then
        run_cmd env DEBIAN_FRONTEND=noninteractive apt-get update
        if [[ $UPGRADE -eq 1 ]]; then
            run_cmd env DEBIAN_FRONTEND=noninteractive apt-get upgrade -y
        fi
        run_cmd env DEBIAN_FRONTEND=noninteractive apt-get install -y "${PACKAGES[@]}"
    else
        if [[ $UPGRADE -eq 1 ]]; then
            run_cmd "$PKG_MANAGER" upgrade -y
        fi
        run_cmd "$PKG_MANAGER" install -y "${PACKAGES[@]}"
    fi
}

ensure_timezone() {
    if command -v timedatectl >/dev/null 2>&1; then
        local current=""
        current=$(timedatectl show --property=Timezone --value 2>/dev/null || true)
        if [[ $current == "$TIMEZONE" ]]; then
            log "timezone already set to $TIMEZONE"
        else
            run_cmd timedatectl set-timezone "$TIMEZONE"
        fi
    elif [[ -L /etc/localtime ]] && [[ $(readlink -f /etc/localtime) == "/usr/share/zoneinfo/$TIMEZONE" ]]; then
        log "timezone already set to $TIMEZONE"
    else
        run_cmd ln -sfn "/usr/share/zoneinfo/$TIMEZONE" /etc/localtime
    fi
    if [[ $PKG_MANAGER == apt ]]; then
        ensure_file /etc/timezone "$TIMEZONE" 0644
    fi
}

ensure_admin_user() {
    if id -u "$ADMIN_USER" >/dev/null 2>&1; then
        log "admin user $ADMIN_USER already exists"
    else
        run_cmd useradd --create-home --shell /bin/bash "$ADMIN_USER"
    fi
    local group="sudo"
    if [[ $PKG_MANAGER != apt ]]; then
        group="wheel"
    fi
    if [[ $APPLY -eq 1 ]]; then
        if [[ " $(id -nG "$ADMIN_USER") " == *" $group "* ]]; then
            log "admin user $ADMIN_USER is already in group $group"
        else
            run_cmd usermod -aG "$group" "$ADMIN_USER"
        fi
    else
        log "would add $ADMIN_USER to group $group"
    fi
}

ensure_sudoers() {
    local path="/etc/sudoers.d/90-$ADMIN_USER"
    ensure_file "$path" "$ADMIN_USER ALL=(ALL) NOPASSWD:ALL" 0440
    if [[ $APPLY -eq 1 ]] && command -v visudo >/dev/null 2>&1; then
        if ! visudo -cf "$path" >/dev/null; then
            rm -f "$path"
            die "sudoers validation failed; removed $path"
        fi
    fi
}

ensure_ssh_key() {
    if [[ -z $SSH_KEY_FILE ]]; then
        log "no SSH key requested; skipping key install"
        return 0
    fi
    if [[ $APPLY -eq 0 ]]; then
        log "would install SSH public key from $SSH_KEY_FILE for $ADMIN_USER"
        return 0
    fi
    local home
    local group
    home=$(getent passwd "$ADMIN_USER" | cut -d: -f6)
    group=$(id -gn "$ADMIN_USER")
    install -d -m 0700 -o "$ADMIN_USER" -g "$group" "$home/.ssh"
    touch "$home/.ssh/authorized_keys"
    chown "$ADMIN_USER:$group" "$home/.ssh/authorized_keys"
    chmod 0600 "$home/.ssh/authorized_keys"
    if grep -qxF -- "$SSH_PUBLIC_KEY" "$home/.ssh/authorized_keys"; then
        log "SSH key already installed for $ADMIN_USER"
    else
        printf '%s\n' "$SSH_PUBLIC_KEY" >> "$home/.ssh/authorized_keys"
        log "installed SSH key for $ADMIN_USER"
    fi
}

ensure_swap() {
    if (( SWAP_GB == 0 )); then
        log "swap setup disabled"
        return 0
    fi
    if [[ -n $(swapon --show --noheadings 2>/dev/null || true) ]]; then
        log "swap is already active; leaving it unchanged"
        return 0
    fi
    local path="/swapfile"
    if [[ $APPLY -eq 0 ]]; then
        log "would create ${SWAP_GB}GiB swap at $path and add it to /etc/fstab"
        return 0
    fi
    if [[ ! -f $path ]]; then
        if ! fallocate -l "${SWAP_GB}G" "$path" 2>/dev/null; then
            dd if=/dev/zero of="$path" bs=1M count=$(( SWAP_GB * 1024 )) status=none
        fi
        chmod 0600 "$path"
        mkswap "$path" >/dev/null
    fi
    swapon "$path"
    if ! grep -q "^${path}[[:space:]]" /etc/fstab; then
        printf '%s none swap sw 0 0\n' "$path" >> /etc/fstab
    fi
    log "ensured ${SWAP_GB}GiB swap at $path"
}

ensure_sysctl() {
    local content='vm.swappiness = 10
net.core.somaxconn = 4096
net.ipv4.tcp_tw_reuse = 1'
    ensure_file /etc/sysctl.d/99-ops-init.conf "$content" 0644
    run_cmd sysctl -q -p /etc/sysctl.d/99-ops-init.conf
}

ensure_firewall() {
    if (( ENABLE_FIREWALL == 0 )); then
        log "firewall setup skipped (use --enable-firewall to opt in)"
        return 0
    fi
    local ports=("$SSH_PORT")
    if (( ${#OPEN_PORTS[@]} > 0 )); then
        ports+=("${OPEN_PORTS[@]}")
    fi
    local port
    if [[ $PKG_MANAGER == apt ]]; then
        if [[ $APPLY -eq 1 ]] && ! command -v ufw >/dev/null 2>&1; then
            die "--enable-firewall requires ufw; add ufw to --packages or install it first"
        fi
        for port in "${ports[@]}"; do
            run_cmd ufw allow "${port}/tcp"
        done
        run_cmd ufw --force enable
    else
        if [[ $APPLY -eq 1 ]] && ! command -v firewall-cmd >/dev/null 2>&1; then
            die "--enable-firewall requires firewalld; add firewalld to --packages or install it first"
        fi
        run_cmd systemctl enable --now firewalld
        for port in "${ports[@]}"; do
            run_cmd firewall-cmd --permanent --add-port="${port}/tcp"
        done
        run_cmd firewall-cmd --reload
    fi
}

ensure_ssh_hardening() {
    if (( DISABLE_PASSWORD_SSH == 0 )); then
        log "SSH password login left unchanged"
        return 0
    fi
    local dropin="/etc/ssh/sshd_config.d/00-ops-hardening.conf"
    if [[ $APPLY -eq 1 ]] && ! grep -qE '^[[:space:]]*Include[[:space:]]+/etc/ssh/sshd_config\.d/' /etc/ssh/sshd_config; then
        die "cannot disable password login: /etc/ssh/sshd_config does not include sshd_config.d"
    fi
    ensure_file "$dropin" "PasswordAuthentication no" 0644
    if [[ $APPLY -eq 1 ]]; then
        if command -v sshd >/dev/null 2>&1 && ! sshd -t; then
            rm -f "$dropin"
            die "sshd configuration test failed; removed $dropin"
        fi
        local service="sshd"
        if [[ -e /lib/systemd/system/ssh.service || -e /usr/lib/systemd/system/ssh.service || -e /etc/systemd/system/ssh.service ]]; then
            service="ssh"
        fi
        run_cmd systemctl reload "$service"
    fi
}

main() {
    if [[ $APPLY -eq 1 ]]; then
        log "Applying server initialization as root"
    else
        log "Dry run; nothing will be changed (use --apply to execute)"
    fi
    install_packages
    ensure_timezone
    ensure_admin_user
    ensure_sudoers
    ensure_ssh_key
    ensure_swap
    ensure_sysctl
    ensure_firewall
    ensure_ssh_hardening
    if [[ $APPLY -eq 1 ]]; then
        log "Server initialization complete."
    else
        log "Dry run complete; re-run with --apply to apply these changes."
    fi
}

detect_os
main
