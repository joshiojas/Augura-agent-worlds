# syntax=docker/dockerfile:1
# The image of `world`: the engine, the built page and the worlds. OpenClaw and the rooms have images of their own.
# Behind a proxy that signs for itself, hand its certificates over with: --secret id=ca,src=ca-bundle.crt

ARG NODE=node:24-alpine@sha256:deb5d6677935319519001805859a80efb24b45a7e9e291f574809f3b938eba6f
ARG PYTHON=python:3.14-slim-bookworm@sha256:4d84f2ac464feeb211ba2fdc3e8766446938404b01ab71b16171404119d20b85

FROM --platform=$BUILDPLATFORM $NODE AS page
WORKDIR /page
COPY page/package.json page/package-lock.json ./
RUN --mount=type=secret,id=ca if [ -s /run/secrets/ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/ca; fi; \
    npm ci --no-audit --no-fund
COPY page/ ./
RUN npm run build

FROM $PYTHON AS packages
COPY engine/requirements.txt /
RUN --mount=type=secret,id=ca if [ -s /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; \
    pip install --no-cache-dir --no-compile --disable-pip-version-check --root-user-action=ignore \
        --only-binary :all: --require-hashes --target /packages -r /requirements.txt

FROM $PYTHON
# A new volume takes over owner and rights of the folder in the image. The rooms (root) write into /wire, we read it.
RUN groupadd --gid 1000 world && useradd --uid 1000 --gid 1000 --no-create-home --home-dir /tmp world \
    && install -d -o 1000 -g 1000 -m 0700 /world /claw && install -d -o 0 -g 1000 -m 0770 /wire
COPY --from=packages /packages /app/packages
COPY engine/worlds /app/engine/worlds
COPY worlds /app/worlds
# One that was copied out of the program can be read by its owner only, and that isn't us in here
RUN chmod -R a+rX /app/worlds
COPY --from=page /page/dist /app/page
COPY LICENSE NOTICE licences page/src/fonts/OFL-*.txt /app/licences/
COPY --from=page /page/node_modules/react/LICENSE /app/licences/react.txt
ENV PYTHONPATH=/app/engine:/app/packages PYTHONUNBUFFERED=1
RUN python -m compileall -q /app/engine /app/packages

ARG AW_VERSION=dev
ENV AW_VERSION=$AW_VERSION
LABEL org.opencontainers.image.title="Augura Agent Worlds: world" \
      org.opencontainers.image.source="https://github.com/joshiojas/Augura-agent-worlds" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.version=$AW_VERSION

WORKDIR /world
USER 1000:1000
EXPOSE 8717
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --start-interval=1s CMD ["python", "-m", "worlds", "healthz"]
ENTRYPOINT ["python", "-m", "worlds"]
