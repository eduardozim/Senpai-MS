# syntax=docker/dockerfile:1
# Imagem do motor de IA do SenpAI (YOLO26 Pose em CUDA 12.6), sem Streamlit.
#
# Contexto de build: raiz do repositório. Comandos e cuidados: docs/SETUP.md, seção 6.
#
# Os pesos do modelo NÃO entram na imagem: monte models/pose/yolo26 em
# /app/models/pose/yolo26 (somente leitura). O manifesto e o SHA-256 são conferidos na carga.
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
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    YOLO_CONFIG_DIR=/tmp/ultralytics \
    YOLO_OFFLINE=1 \
    SENPAI_MODEL_MANIFEST=/app/models/pose/yolo26/manifest.json

COPY requirements/engine-py311-linux-cu126.txt /tmp/requirements.txt
# O torch +cu126 vem do índice do PyTorch; os hashes do lockfile garantem os mesmos arquivos.
RUN pip install --require-hashes --no-deps \
        --index-url https://pypi.org/simple --extra-index-url https://download.pytorch.org/whl/cu126 \
        -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt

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
# Os testes ficam em /app/<pacote>/tests, com a mesma estrutura do repositório:
# os conftest localizam os pesos em /app/models/pose/yolo26 (volume).
# Dois arquivos de configuração do legado que testes do motor usam como referência (somente dados).
COPY legacy/streamlit/config/calibration_profiles.json legacy/streamlit/config/exercise_catalog.json \
     /app/legacy/streamlit/config/
COPY --chmod=755 infrastructure/docker/ai-engine/run-tests.sh /app/run-tests.sh
CMD ["/app/run-tests.sh"]
