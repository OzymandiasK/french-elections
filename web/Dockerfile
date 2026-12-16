# syntax=docker/dockerfile:1.7
# =============================================================================
# France 2027 — Bas les masques (`french-elections-web`)
# Production Multi-Stage Next.js 15 Standalone Dockerfile for GCP Cloud Run
#
# Build from the repository root so `web/scripts/sync-portraits.mjs` and
# `web/src/lib/data.ts` can resolve `../data/` deterministically:
#   docker build -f web/Dockerfile -t french-elections-web:local .
# =============================================================================

# -----------------------------------------------------------------------------
# Stage 1: Install production + build dependencies deterministically
# -----------------------------------------------------------------------------
FROM node:22-alpine AS deps

RUN apk add --no-cache libc6-compat

WORKDIR /app/web

COPY web/package.json web/package-lock.json ./
# `--legacy-peer-deps` keeps deterministic `npm ci` compatible across npm 10 (node:22-alpine /
# Cloud Build) and npm 11 lockfiles where optional peer `@swc/helpers` is omitted by npm 11.
RUN npm ci --legacy-peer-deps

# -----------------------------------------------------------------------------
# Stage 2: Build Next.js standalone bundle & 91+ SSG pages from ../data/
# -----------------------------------------------------------------------------
FROM node:22-alpine AS builder

RUN apk add --no-cache libc6-compat

WORKDIR /app/web

ENV NEXT_TELEMETRY_DISABLED=1
# Ensure zero GCP/Firestore network calls ever occur during static generation
ENV QUIZ_STATS_BACKEND=memory

COPY --from=deps /app/web/node_modules ./node_modules
# `.dockerignore` strips `data/blind/` and `data/cache/` before build context upload
COPY data /app/data
COPY web /app/web

ARG NEXT_PUBLIC_SITE_URL=""
ARG NEXT_PUBLIC_EXPORT_BASE_URL=""
ARG NEXT_PUBLIC_RECAPTCHA_SITE_KEY=""
ARG NEXT_PUBLIC_CONTACT_EMAIL=""
ENV NEXT_PUBLIC_SITE_URL="${NEXT_PUBLIC_SITE_URL}" \
    NEXT_PUBLIC_EXPORT_BASE_URL="${NEXT_PUBLIC_EXPORT_BASE_URL}" \
    NEXT_PUBLIC_RECAPTCHA_SITE_KEY="${NEXT_PUBLIC_RECAPTCHA_SITE_KEY}" \
    NEXT_PUBLIC_CONTACT_EMAIL="${NEXT_PUBLIC_CONTACT_EMAIL}"

# Runs `prebuild` (`scripts/sync-portraits.mjs` -> `public/portraits/`) then `next build`
RUN npm run build

# -----------------------------------------------------------------------------
# Stage 3: Minimal non-root Cloud Run runtime image (port 8080)
# -----------------------------------------------------------------------------
FROM node:22-alpine AS runner

WORKDIR /app/web

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=8080 \
    HOSTNAME=0.0.0.0

RUN addgroup --system --gid 1001 nodejs \
    && adduser --system --uid 1001 nextjs

# Copy Next.js standalone server, static chunks, and synced public assets (portraits + seals)
COPY --from=builder --chown=nextjs:nodejs /app/web/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/web/.next/static ./.next/static
COPY --from=builder --chown=nextjs:nodejs /app/web/public ./public

# Copy validated read-only corpus to `/app/data` so `path.resolve(process.cwd(), "..", "data")`
# in `web/src/lib/data.ts` resolves identically at runtime for any dynamic server route.
COPY --from=builder --chown=nextjs:nodejs /app/data /app/data

USER nextjs

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:' + (process.env.PORT || 8080) + '/api/health').then((r) => process.exit(r.ok ? 0 : 1)).catch(() => process.exit(1))"

CMD ["node", "server.js"]
