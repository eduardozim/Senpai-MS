# syntax=docker/dockerfile:1
# Imagens do site institucional (`senpai_site`) e do sistema (`senpai_web`) (F07-08a, #162; decisões HH2 a HH4).
#
# Um build só, em duas etapas: o Node instala as dependências pelo package-lock.json da raiz (npm ci, sem scripts)
# e gera os dois `dist`; o nginx serve os arquivos estáticos. Os alvos `site` e `sistema` escolhem o que vai em
# cada imagem. O `config.json` de cada ambiente é montado por volume (decisão Y7): o mesmo build serve todos.
#
# Contexto de build: raiz do repositório. Comandos e cuidados: docs/SETUP.md, seção 17.
#
# Nenhum modelo de pose entra na imagem (decisão D3 da F04; #5): no sistema servido aqui, a análise fica
# indisponível, como em qualquer ambiente publicado.

# Node 26.15.0, a mesma versão do CI, fixado pelo digest (publicado em 2026-12-09).
FROM node:26.15.0-bookworm-slim@sha256:4a5807762790d6e489c993634938788d597859e636be4c5219f4f3690119ba2f AS build

WORKDIR /src
ENV NPM_CONFIG_UPDATE_NOTIFIER=false \
    NPM_CONFIG_FUND=false \
    NPM_CONFIG_AUDIT=false

# Só os manifestos primeiro: a camada do npm ci é reaproveitada enquanto o lockfile não muda.
COPY package.json package-lock.json tsconfig.base.json ./
COPY packages/ui/package.json packages/ui/package.json
COPY packages/browser-engine/package.json packages/browser-engine/package.json
COPY apps/site/package.json apps/site/package.json
COPY apps/frontend/package.json apps/frontend/package.json

# ca_local: segredo opcional do BuildKit com a CA de um antivírus que inspeciona o HTTPS (#106). Quando presente,
# é somada às CAs do Node só neste RUN; a verificação continua ligada e a CA não fica na imagem.
RUN --mount=type=secret,id=ca_local,required=false \
    set -eu; \
    if [ -s /run/secrets/ca_local ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/ca_local; fi; \
    npm ci --ignore-scripts

COPY packages/ui packages/ui
COPY packages/browser-engine packages/browser-engine
COPY apps/site apps/site
COPY apps/frontend apps/frontend

# O build de cada app confere o próprio dist (CSP, noindex, robots, config.json e nenhum modelo).
RUN npm run build -w apps/site && npm run build -w apps/frontend

# nginx 1.30.9 (Alpine), fixado pelo digest (publicado em 2026-12-09). Licença BSD-2-Clause.
FROM nginx:1.30-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce AS nginx-base
# Sem a página padrão do nginx; os cabeçalhos comuns ficam num arquivo incluído pelos dois servidores.
RUN rm -rf /usr/share/nginx/html/* /etc/nginx/conf.d/default.conf
COPY infrastructure/docker/web/cabecalhos.conf /etc/nginx/snippets/cabecalhos.conf

FROM nginx-base AS site
COPY infrastructure/docker/web/site.conf /etc/nginx/conf.d/site.conf
COPY --from=build /src/apps/site/dist /usr/share/nginx/html

FROM nginx-base AS sistema
COPY infrastructure/docker/web/sistema.conf /etc/nginx/conf.d/sistema.conf
COPY --from=build /src/apps/frontend/dist /usr/share/nginx/html
