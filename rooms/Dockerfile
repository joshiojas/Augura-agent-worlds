# syntax=docker/dockerfile:1
# The rooms: one small computer for everybody, and the program that keeps their rooms apart.
# It is built from the top of the repository: docker build -f rooms/Dockerfile .
# Building it fetches programs, running it needs no network.
# The same Python as in the image of the world, so that it is downloaded once.
ARG PYTHON=python:3.14-slim-bookworm@sha256:4d84f2ac464feeb211ba2fdc3e8766446938404b01ab71b16171404119d20b85

FROM $PYTHON AS clock
RUN --mount=type=secret,id=ca,target=/run/ca.crt,required=false \
    if [ -s /run/ca.crt ]; then echo 'Acquire::https::CAInfo "/run/ca.crt";' > /etc/apt/apt.conf.d/99-ca; fi \
 && apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev
COPY rooms/clock.c /
RUN gcc -O2 -Wall -Werror -shared -fPIC -o /world-clock.so /clock.c

FROM $PYTHON

# A proxy that signs for itself can hand in its certificates: docker build --secret id=ca,src=bundle.crt
RUN --mount=type=secret,id=ca,target=/run/ca.crt,required=false \
    if [ -s /run/ca.crt ]; then echo 'Acquire::https::CAInfo "/run/ca.crt";' > /etc/apt/apt.conf.d/99-ca; fi \
 && apt-get update \
 && apt-get install -y --no-install-recommends \
      bc bsdextrautils figlet file jq less ncal patch procps sqlite3 tree unzip zip \
 && rm -rf /var/lib/apt/lists/* /etc/apt/apt.conf.d/99-ca /usr/local/bin/pip* \
 && find / -xdev -perm /6000 -type f -exec chmod a-s {} +

COPY --from=clock /world-clock.so /usr/local/lib/world-clock.so
COPY rooms/no-internet /usr/local/bin/no-internet
COPY rooms/roomkeeper /opt/rooms/roomkeeper
COPY LICENSE NOTICE licences /app/licences/

# Who is on this computer changes with whoever sits at it, so the two lists lie in memory.
RUN chmod 755 /usr/local/bin/no-internet \
 && for name in apt apt-get curl git npm ping pip pip3 ssh sudo wget; do ln -s no-internet /usr/local/bin/$name; done \
 && python3 -BPm compileall -q --invalidation-mode unchecked-hash /opt/rooms/roomkeeper \
 && chmod -R go= /opt/rooms \
 && ln -sf /run/passwd /etc/passwd && ln -sf /run/group /etc/group \
 && mkdir -p /rooms /wire && chmod 700 /rooms && chown 0:1000 /wire && chmod 770 /wire

ARG AW_VERSION=dev
LABEL org.opencontainers.image.title="Augura Agent Worlds: rooms" \
      org.opencontainers.image.source="https://github.com/joshiojas/Augura-agent-worlds" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.version=$AW_VERSION
ENV AW_VERSION=$AW_VERSION PYTHONPATH=/opt/rooms PYTHONUNBUFFERED=1
USER 0:0
WORKDIR /
VOLUME ["/rooms", "/wire"]
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --start-interval=1s \
    CMD ["python3", "-BPm", "roomkeeper", "hello"]
ENTRYPOINT ["python3", "-BPm", "roomkeeper"]
