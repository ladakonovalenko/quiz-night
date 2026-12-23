# nginx for production: serves the built frontend and proxies the API (with WebSockets).
#
#   docker build -f deploy/nginx/Dockerfile .
#
# Build context = the repository root (it needs frontend/ and deploy/nginx/).

# ---------- build the frontend ----------
FROM node:22-alpine AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# The app calls the API on its own site (/api, proxied by this nginx; S-08). An absolute
# address can still be baked in with --build-arg API_URL=..., but cookies need one site.
ARG API_URL=/api
ENV VITE_API_URL=$API_URL
RUN npm run build

# ---------- nginx ----------
FROM nginx:1.27-alpine
# The official image renders /etc/nginx/templates/*.template into /etc/nginx/conf.d/
# with envsubst at start-up (only variables that exist in the environment are replaced,
# so nginx's own $host, $uri ... stay as they are).
COPY deploy/nginx/templates/ /etc/nginx/templates/
COPY --from=frontend /src/dist /usr/share/nginx/html
