# syntax=docker/dockerfile:1
# The image of `openclaw`: one OpenClaw gateway that thinks for everybody and does nothing else.
# It is built from the top of the repository: docker build -f openclaw/Dockerfile .
# Behind a proxy that signs for itself, hand its certificates over with: --secret id=ca,src=ca-bundle.crt

ARG NODE=node:24-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202

# Fetches the packages for the processor the image is meant for, whichever one builds it. The only thing of them that
# runs here is the last step of OpenClaw's own installation, which tidies up its files.
FROM --platform=$BUILDPLATFORM $NODE AS packages
ARG TARGETARCH
WORKDIR /out/app
COPY openclaw/package.json openclaw/package-lock.json ./
RUN --mount=type=secret,id=ca if [ -s /run/secrets/ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/ca; fi; \
    case "$TARGETARCH" in amd64) cpu=x64 ;; *) cpu=$TARGETARCH ;; esac; \
    npm ci --omit=dev --ignore-scripts --os=linux --cpu="$cpu" --libc=glibc --no-audit --no-fund \
    && node node_modules/openclaw/scripts/postinstall-bundled-plugins.mjs
# What a gateway without a page, tools and channels never opens. It is about a third of the whole.
RUN cd node_modules \
    && rm -rf @trycua @esbuild esbuild npm openclaw/docs openclaw/dist/control-ui openclaw/dist/worker-artifacts \
    && find . -name '*.map' -delete && install -d -o 1000 -g 1000 -m 0700 /out/claw

FROM $NODE
COPY --from=packages /out/ /
COPY openclaw/plugin /app/only-their-words
COPY openclaw/start openclaw/healthy openclaw/claude-sign-in /usr/local/bin/
COPY LICENSE NOTICE licences /app/licences/

# What OpenClaw remembers is gone with the container. In the volume are its settings, its scratch folder (it wants 512
# MB of free space there), and Claude Code for those who want it.
ENV HOME=/tmp/home OPENCLAW_STATE_DIR=/tmp/openclaw TMPDIR=/claw/tmp \
    OPENCLAW_CONFIG_PATH=/claw/openclaw.json OPENCLAW_CONFIG_READONLY=1 OPENCLAW_GATEWAY_STARTUP_TRACE=0 \
    OPENCLAW_OFFLINE=1 OPENCLAW_NO_AUTO_UPDATE=1 OPENCLAW_NO_RESPAWN=1 OPENCLAW_TRAJECTORY=0 \
    OPENCLAW_DISABLE_BONJOUR=1 OPENCLAW_SKIP_CHANNELS=1 OPENCLAW_SKIP_CRON=1 DO_NOT_TRACK=1
# Half of the memory it would take otherwise.
ENV NODE_OPTIONS="--max-old-space-size=400 --max-semi-space-size=4" \
    MALLOC_ARENA_MAX=1 MALLOC_TRIM_THRESHOLD_=65536 MALLOC_MMAP_THRESHOLD_=65536
# Settings of Claude Code's own: it keeps no questions on the disk, and gives up soon so the page can say why.
ENV CLAUDE_CODE=2.1.352 CLAUDE_CONFIG_DIR=/claw/claude/home \
    CLAUDE_CODE_SKIP_PROMPT_HISTORY=1 CLAUDE_CODE_MAX_RETRIES=2 CLAUDE_CODE_MAX_OUTPUT_TOKENS=4000 \
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 DISABLE_AUTOUPDATER=1 \
    PATH=/claw/claude/program/node_modules/.bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

ARG AW_VERSION=dev
LABEL org.opencontainers.image.title="Augura Agent Worlds: openclaw" \
      org.opencontainers.image.source="https://github.com/joshiojas/Augura-agent-worlds" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.version=$AW_VERSION

WORKDIR /tmp
USER 1000:1000
EXPOSE 18789
# Ten seconds are the rule. A very slow computer needs minutes, and an update shouldn't go back to the old one for that.
HEALTHCHECK --interval=30s --timeout=5s --start-period=600s --start-interval=2s CMD ["healthy"]
ENTRYPOINT ["start"]
