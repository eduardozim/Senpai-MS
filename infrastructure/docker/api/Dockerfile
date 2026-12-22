# syntax=docker/dockerfile:1
# Imagem da API do SenpAI (FastAPI no uvicorn; F06-02, #106, decisão O3). A mesma imagem roda o trabalhador da fila
# de análises (`python -m senpai_backend trabalhador`; F06-06, #114, decisão S2).
#
# Contexto de build: raiz do repositório. Comandos e cuidados: docs/SETUP.md, seção 14.
#
# Usa o mesmo lockfile do CI (requirements/ci-py311-linux.txt), com hashes; ele traz também OpenCV e as
# ferramentas de teste, que a API não usa. Um lockfile só de execução fica para depois.
#
# --no-access-log: o log de acesso do uvicorn repete o caminho com a query string. A API registra a própria
# linha por requisição, sem dados (senpai_backend/api/logs.py).

# Python 3.11.9, a mesma versão do ambiente de referência; base fixada pelo digest (a mesma do motor).
FROM python:3.11.9-slim-bookworm@sha256:8fb099199b9f2d70342674bd9dbccd3ed03a258f26bbd1d556822c6dfc60c317

# Bibliotecas de sistema exigidas pelo opencv-python, que o ai-engine e o video-engine importam (F06-06, #114).
# As mesmas da imagem do motor (não fixadas por versão: ver docs/F02-fundacao.md).
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# ca_local: segredo opcional do BuildKit com a CA de um antivírus que inspeciona o HTTPS da máquina (#106).
# Quando presente, é somada às CAs do pip só neste RUN; a verificação continua ligada e a CA não fica na imagem.
# Sem ele (CI e demais máquinas), o pip usa só as CAs dele. Ver docs/SETUP.md, seção 7.
# O lockfile da imagem é o do CI mais o extra [ia] do backend (SDK da Anthropic, A4b; fora do ambiente de testes).
COPY requirements/imagem-py311-linux.txt /tmp/requirements.txt
RUN --mount=type=secret,id=ca_local,required=false \
    set -eu; \
    if [ -s /run/secrets/ca_local ]; then \
        cat "$(python -c 'import pip._vendor.certifi as c; print(c.where())')" /run/secrets/ca_local > /tmp/ca.pem; \
        export PIP_CERT=/tmp/ca.pem; \
    fi; \
    pip install --require-hashes --no-deps --index-url https://pypi.org/simple -r /tmp/requirements.txt; \
    rm -f /tmp/requirements.txt /tmp/ca.pem

WORKDIR /app
# Só o código e o pyproject: sem testes, sem alembic.ini e sem o openapi.json (as migrações vão no pacote).
# O senpai-schemas (packages/schemas) traz o contrato pose.v1 que valida os keypoints (F06-05, #112).
# Regras, motor de IA e leitura de vídeo entram para o trabalhador (F06-06, #114): o ai-engine traz o catálogo de
# exercícios do treino como dado do pacote.
COPY packages/schemas/pyproject.toml packages/schemas/pyproject.toml
COPY packages/schemas/src packages/schemas/src
COPY packages/kendo-rules/pyproject.toml packages/kendo-rules/pyproject.toml
COPY packages/kendo-rules/src packages/kendo-rules/src
COPY services/video-engine/pyproject.toml services/video-engine/pyproject.toml
COPY services/video-engine/src services/video-engine/src
COPY services/ai-engine/pyproject.toml services/ai-engine/pyproject.toml
COPY services/ai-engine/src services/ai-engine/src
COPY apps/backend/pyproject.toml apps/backend/pyproject.toml
COPY apps/backend/src apps/backend/src
# --no-build-isolation: usa o setuptools do lockfile (com hash), sem baixar ferramentas de build.
RUN pip install --no-deps --no-build-isolation ./packages/schemas ./packages/kendo-rules ./services/video-engine \
        ./services/ai-engine ./apps/backend \
    && rm -rf /app/apps /app/packages /app/services

# /emails: pasta dos e-mails locais (F06-03, #108); /objetos: vídeos e keypoints cifrados (F06-05, #112).
# As duas são montadas pelo Compose; o volume nomeado herda o dono.
RUN useradd --create-home --uid 1000 senpai \
    && mkdir /emails /objetos && chown senpai:senpai /emails /objetos
USER senpai

EXPOSE 8000
CMD ["uvicorn", "senpai_backend.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", \
     "--no-access-log", "--no-server-header"]
