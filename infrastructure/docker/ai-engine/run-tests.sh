#!/bin/sh
# Roda a suíte de cada pacote com a própria configuração (pyproject.toml), como no Windows.
# Os testes diferenciais contra o legado (marca "legacy") ficam de fora: o legado não entra na imagem.
status=0
for pkg in packages/kendo-rules packages/schemas services/video-engine services/ai-engine; do
    echo "=== $pkg"
    (cd "/app/$pkg" && python -m pytest -p no:cacheprovider -m "not legacy" -q) || status=1
done
exit $status
