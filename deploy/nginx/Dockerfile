# nginx for production: serves the built frontend and proxies the API (with WebSockets).
#
#   docker build -f deploy/nginx/Dockerfile --build-arg API_URL=https://api.example.com .
#
# Build context = the repository root (it needs frontend/ and deploy/nginx/).

# ---------- build the frontend ----------
FROM node:22-alpine AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# The browser calls the API here (baked into the JavaScript at build time).
ARG API_URL
RUN test -n "$API_URL" || (echo "Set --build-arg API_URL=https://api.your-domain" && exit 1)
ENV VITE_API_URL=$API_URL
RUN npm run build

# ---------- nginx ----------
FROM nginx:1.27-alpine
# The official image renders /etc/nginx/templates/*.template into /etc/nginx/conf.d/
# with envsubst at start-up (only variables that exist in the environment are replaced,
# so nginx's own $host, $uri ... stay as they are).
COPY deploy/nginx/templates/ /etc/nginx/templates/
COPY --from=frontend /src/dist /usr/share/nginx/html
