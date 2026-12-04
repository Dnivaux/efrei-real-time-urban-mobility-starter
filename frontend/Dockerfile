# syntax=docker/dockerfile:1.7
# Image du dashboard React — build Node puis service statique par nginx non-root.
# Étape exécutée sur l'architecture de la machine de build (pas d'émulation QEMU) :
# elle ne produit que des fichiers statiques, identiques pour amd64 et arm64.
FROM --platform=$BUILDPLATFORM node:22-alpine AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ARG APP_VERSION=dev
ENV VITE_APP_VERSION=${APP_VERSION}
RUN npm run build

# Branche mainline de nginx : c'est elle qui reçoit les correctifs en premier (la 1.27,
# abandonnée, et la stable 1.30.6 portaient des CVE critiques signalées par Trivy).
FROM nginxinc/nginx-unprivileged:mainline-alpine AS runtime
# Correctifs de sécurité Alpine publiés depuis la construction de l'image de base,
# puis retour à l'utilisateur non-root de l'image (UID 101).
USER root
RUN apk upgrade --no-cache
USER 101
ARG APP_VERSION=dev
ARG GIT_COMMIT=unknown
LABEL org.opencontainers.image.title="mobility-frontend" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${GIT_COMMIT}"
# Adresse de l'API (service Kubernetes / docker compose), substituée au démarrage par envsubst.
ENV API_UPSTREAM=http://api:8000 \
    NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1
COPY frontend/nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY frontend/nginx/security-headers.conf /etc/nginx/snippets/security-headers.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1
