# Official image has no Redis driver. This stage only downloads the plugin.
FROM debian:bookworm-slim AS plugins
# BuildKit sets this (amd64 or arm64). It is not a version pin.
ARG TARGETARCH
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl unzip \
    && rm -rf /var/lib/apt/lists/*
RUN case "$TARGETARCH" in arm64) arch=arm64 ;; *) arch=x64 ;; esac \
    && curl -fsSL -o /tmp/redis.zip \
       "https://github.com/nicholas-papachriston/tabularis-redis-plugin/releases/download/v0.2.0/redis-plugin-rust-linux-${arch}.zip" \
    && mkdir -p /plugins/redis-rust \
    && unzip /tmp/redis.zip -d /plugins/redis-rust \
    && chmod 755 /plugins/redis-rust/tabularis-redis-plugin-rust

# jq writes the default MariaDB and Redis connections before the server starts.
FROM ghcr.io/tabularisdb/tabularis:0.36.0
USER root
RUN apt-get update && apt-get install -y --no-install-recommends jq \
    && rm -rf /var/lib/apt/lists/*
USER 10001
COPY --from=plugins /plugins /opt/tabularis/plugins
# Copies the plugin into /data, seeds connections, then calls the official entrypoint.
COPY --chmod=755 docker-entrypoint.sh /usr/local/bin/tabularis-entrypoint.sh
ENTRYPOINT ["tini", "--", "tabularis-entrypoint.sh"]
CMD ["web"]
