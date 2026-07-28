FROM ubuntu:24.04

ARG SERVER_PORT=25565
ENV SERVER_PORT=${SERVER_PORT} \
    DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
	&& apt-get install -y --no-install-recommends \
		bash coreutils python3 curl ca-certificates gosu tini \
	&& rm -rf /var/lib/apt/lists/*

# Install every Temurin major version referenced by config/java_matrix.py
# (8 / 16 / 17 / 21 / 25) via Adoptium's "latest binary for feature version"
# API. Downloading tarballs directly (instead of apt) keeps the build
# reproducible even for EOL feature versions that may drop out of package
# repos. Uses the "jdk" image type uniformly: feature version 16 was never
# published as a standalone "jre" by Adoptium, only as a full JDK.
RUN set -eux; \
	for v in 8 16 17 21 25; do \
		mkdir -p "/opt/java/${v}"; \
		curl -fsSL "https://api.adoptium.net/v3/binary/latest/${v}/ga/linux/x64/jdk/hotspot/normal/eclipse?project=jdk" -o "/tmp/temurin-${v}.tar.gz"; \
		tar -xzf "/tmp/temurin-${v}.tar.gz" -C "/opt/java/${v}" --strip-components=1; \
		rm "/tmp/temurin-${v}.tar.gz"; \
		"/opt/java/${v}/bin/java" -version; \
	done

RUN groupadd -g 10000 minecraft \
	&& useradd -u 10000 -g minecraft -m -d /home/minecraft -s /usr/sbin/nologin minecraft

WORKDIR /minecraft

COPY config /opt/urrahosting/config
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
COPY rcon-client.py /usr/local/bin/rcon-client.py
RUN chmod +x /usr/local/bin/docker-entrypoint.sh /usr/local/bin/rcon-client.py

EXPOSE ${SERVER_PORT}/tcp
EXPOSE ${SERVER_PORT}/udp

ENTRYPOINT ["tini", "--", "/usr/local/bin/docker-entrypoint.sh"]
