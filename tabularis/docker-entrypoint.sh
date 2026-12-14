#!/bin/sh
set -eu

data="${TABULARIS_DATA_DIR:-/data}"

# /data is a volume, so bundled plugins are copied in on every start.
plugin_dir="$data/.local/share/tabularis/plugins"
mkdir -p "$plugin_dir"
for plugin in /opt/tabularis/plugins/*; do
    name=$(basename "$plugin")
    rm -rf "${plugin_dir:?}/$name"
    cp -r "$plugin" "$plugin_dir/$name"
done

# Browser URL. The process still listens on 8080; this port is the Nginx port.
web_port="${TABULARIS_WEB_PORT:-${TABULARIS_PORT:-8080}}"
if [ -z "${TABULARIS_PUBLIC_URL:-}" ]; then
    scheme=http
    [ "${SSL_ENABLE:-false}" = "true" ] && scheme=https
    TABULARIS_PUBLIC_URL="${scheme}://${HOSTNAME:-localhost}:${web_port}"
fi
TABULARIS_PUBLIC_URL="${TABULARIS_PUBLIC_URL%/}"
case "$TABULARIS_PUBLIC_URL" in
    https://*) ;;
    http://*)
        origin="${TABULARIS_PUBLIC_URL#http://}"
        origin="${origin%%/*}"
        case "$origin" in
            localhost | localhost:* | 127.0.0.1 | 127.0.0.1:* | "[::1]" | "[::1]":*) ;;
            *)
                echo "tabularis: ${TABULARIS_PUBLIC_URL} is not allowed. Turn on SSL_ENABLE, or set HOSTNAME to localhost." >&2
                exit 1
                ;;
        esac
        ;;
    *)
        echo "tabularis: TABULARIS_PUBLIC_URL must start with http:// or https://" >&2
        exit 1
        ;;
esac
export TABULARIS_PUBLIC_URL

# Loopback on the same scheme and port, so localhost works beside the LAN URL.
allow() {
    origin=$1
    [ "$origin" = "$TABULARIS_PUBLIC_URL" ] && return 0
    case ",${TABULARIS_ALLOWED_ORIGINS:-}," in
        *,"$origin",*) return 0 ;;
    esac
    TABULARIS_ALLOWED_ORIGINS="${TABULARIS_ALLOWED_ORIGINS:+$TABULARIS_ALLOWED_ORIGINS,}$origin"
}
scheme="${TABULARIS_PUBLIC_URL%%://*}"
allow "${scheme}://localhost:${web_port}"
allow "${scheme}://127.0.0.1:${web_port}"
export TABULARIS_ALLOWED_ORIGINS

# Redis plugin needs this. It cannot be combined with managed-only.
export TABULARIS_ALLOW_HIGH_RISK=true

# Refresh host, account and password. Keep name, color and other edits.
connections="$data/connections.json"
[ -f "$connections" ] || printf '%s\n' '{"groups":[],"connections":[]}' > "$connections"

upsert() {
    tmp="$connections.tmp"
    jq --arg id "$1" --arg name "$2" --argjson params "$3" '
        .groups //= [] | .connections //= [] |
        if any(.connections[]; .id == $id) then
            .connections |= map(
                if .id == $id then .managed = false | .params = ((.params // {}) + $params) else . end
            )
        else
            .connections += [{id: $id, name: $name, managed: false, params: $params}]
        end
    ' "$connections" > "$tmp"
    mv "$tmp" "$connections"
}

db_password="${DB_ROOT_PASSWORD:-}"
if [ "${#db_password}" -ge 4 ]; then
    upsert provisioned-mariadb MariaDB "$(jq -n \
        --arg password "$db_password" --arg database "${DB_DATABASE:-app}" \
        '{driver:"mysql", host:"mariadb", port:3306, username:"root", password:$password, database:$database}')"
    echo "tabularis: default connection mariadb ready" >&2
else
    echo "tabularis: skipped MariaDB connection, DB_ROOT_PASSWORD must be at least 4 characters" >&2
fi

redis_password="${REDIS_PASSWORD:-}"
if [ "${#redis_password}" -ge 4 ]; then
    upsert provisioned-redis Redis "$(jq -n \
        --arg password "$redis_password" \
        '{driver:"redis-rust", host:"redis", port:6379, username:"default", password:$password, database:"0"}')"
    echo "tabularis: default connection redis ready" >&2
else
    echo "tabularis: skipped Redis connection, REDIS_PASSWORD must be at least 4 characters" >&2
fi
chmod 600 "$connections"

# Welcome screen stays off. The web UI reads showWelcome from config.json.
config="$data/config.json"
[ -f "$config" ] || printf '%s\n' '{}' > "$config"
tmp="$config.tmp"
jq '.showWelcome = false' "$config" > "$tmp"
mv "$tmp" "$config"

if [ "${1:-}" = "web" ]; then
    shift
fi
exec docker-entrypoint.sh web "$@"
