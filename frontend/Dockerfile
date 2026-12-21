# =============================================================================
# frontend/Dockerfile — admin dashboard served by Caddy (HTTPS)
# =============================================================================
# Stage 1 builds the React app with Node; stage 2 ships only the static files
# and Caddy. No Node runtime, no source code, no secrets in the final image.
# Build context is the repository root (see docker-compose.yml `web`).
# =============================================================================

FROM node:22-alpine AS build
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# Same-origin API behind Caddy's /api/* route.
ENV VITE_API_BASE_URL=/api
RUN npm run build

FROM caddy:2-alpine
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /src/dist /srv/vpn-admin
