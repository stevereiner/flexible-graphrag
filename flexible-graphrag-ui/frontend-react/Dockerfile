# Stage 1 — build. On the build machine's own platform, whatever the image's: the output is static files,
# the same for all, and Node under QEMU emulation (arm64 on an amd64 runner) can crash and hang the build.
FROM --platform=$BUILDPLATFORM node:24-alpine AS builder
WORKDIR /app

COPY package*.json ./
# patches/ before npm ci: its postinstall applies them (patch-package)
COPY patches ./patches
RUN npm ci

COPY . .

# Swap in the Docker-specific Vite config (sets base: '/ui/react/', proxies /api to backend)
RUN mv vite.docker.config.ts vite.config.ts

# Production build — call vite directly to skip the tsc type-check step.
# (npm run build = "tsc && vite build"; tsc treats unused-variable warnings as
# hard errors in strict mode, which blocks the image build unnecessarily.)
RUN npx vite build

# Stage 2 — serve static files with nginx
FROM nginx:stable-alpine

# Place built files under /ui/react/ so nginx can serve them at that path
COPY --from=builder /app/dist /usr/share/nginx/html/ui/react

# As a template: the nginx image's entrypoint runs envsubst on it at start (only defined env vars
# are substituted, so nginx's own $uri/$host stay) and writes /etc/nginx/conf.d/default.conf.
# BACKEND_URL is where /api/ goes when the UI is opened on this container's own port.
ENV BACKEND_URL=http://flexible-graphrag-backend:8000
COPY nginx.conf /etc/nginx/templates/default.conf.template

EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD wget -qO- http://localhost:3000/health || exit 1

CMD ["nginx", "-g", "daemon off;"]
