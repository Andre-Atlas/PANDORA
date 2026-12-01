# Contexto de build: a raiz do repositório (`docker compose build web`).
FROM node:24-slim

WORKDIR /repo
ENV NEXT_TELEMETRY_DISABLED=1

# Dependências primeiro, para o cache do Docker sobreviver a mudanças no código.
COPY package.json package-lock.json ./
COPY apps/web/package.json apps/web/
COPY frontend/design-system/package.json frontend/design-system/
RUN npm ci

COPY frontend/design-system frontend/design-system
COPY apps/web apps/web

# O Next grava as variáveis NEXT_PUBLIC_* no pacote durante o build.
ARG NEXT_PUBLIC_PANDORA_API_URL=http://localhost:8000
ARG NEXT_PUBLIC_PANDORA_DADOS_REAIS=1
RUN npm run build -w @pandora/web && chown -R node:node apps/web/.next

USER node
EXPOSE 3000
HEALTHCHECK --interval=10s --timeout=5s --retries=6 \
  CMD node -e "fetch('http://localhost:3000').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"

WORKDIR /repo/apps/web
CMD ["node", "/repo/node_modules/next/dist/bin/next", "start", "-H", "0.0.0.0", "-p", "3000"]
