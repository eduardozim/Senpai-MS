# syntax=docker/dockerfile:1
# Imagem do motor de IA do SenpAI (análise sobre a pose.v1), sem Streamlit, sem GPU e sem modelo.
#
# Contexto de build: raiz do repositório. Comandos e cuidados: docs/SETUP.md, seção 6.
#
# A pose roda só no navegador (ADR 0006): a imagem não tem PyTorch, CUDA nem os pesos (#83).
# Usa o mesmo lockfile do CI (requirements/ci-py311-linux.txt), que traz também as ferramentas de teste;
# um lockfile só de execução pode vir com a API da F06.
#
# Estágios:
#   runtime: motor e dependências (lockfile com hashes)
#   test:    runtime + testes dos quatro pacotes

# Python 3.11.9, a mesma versão do ambiente de referência; base fixada pelo digest.
FROM python:3.11.9-slim-bookworm@sha256:8fb099199b9f2d70342674bd9dbccd3ed03a258f26bbd1d556822c6dfc60c317 AS runtime

# Bibliotecas de sistema exigidas pelo opencv-python (não fixadas por versão: ver docs/F02-fundacao.md).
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
COPY requirements/ci-py311-linux.txt /tmp/requirements.txt
RUN --mount=type=secret,id=ca_local,required=false \
    set -eu; \
    if [ -s /run/secrets/ca_local ]; then \
        cat "$(python -c 'import pip._vendor.certifi as c; print(c.where())')" /run/secrets/ca_local > /tmp/ca.pem; \
        export PIP_CERT=/tmp/ca.pem; \
    fi; \
    pip install --require-hashes --no-deps --index-url https://pypi.org/simple -r /tmp/requirements.txt; \
    rm -f /tmp/requirements.txt /tmp/ca.pem

WORKDIR /app
COPY packages/kendo-rules packages/kendo-rules
COPY packages/schemas packages/schemas
COPY services/video-engine services/video-engine
COPY services/ai-engine services/ai-engine
# --no-build-isolation: usa o setuptools do lockfile (com hash), sem baixar ferramentas de build.
RUN pip install --no-deps --no-build-isolation \
        ./packages/kendo-rules ./packages/schemas ./services/video-engine ./services/ai-engine \
    && rm -rf /app/packages/*/build /app/services/*/build

COPY infrastructure/docker/ai-engine/smoke.py /app/smoke.py

RUN useradd --create-home --uid 1000 senpai
USER senpai

CMD ["python", "/app/smoke.py"]


FROM runtime AS test
# Os testes ficam em /app/<pacote>/tests, com a mesma estrutura do repositório.
# Dois arquivos de configuração do legado que testes do motor usam como referência (somente dados).
COPY legacy/streamlit/config/calibration_profiles.json legacy/streamlit/config/exercise_catalog.json \
     /app/legacy/streamlit/config/
COPY --chmod=755 infrastructure/docker/ai-engine/run-tests.sh /app/run-tests.sh
CMD ["/app/run-tests.sh"]
