"""Motor de IA do SenpAI, independente do Streamlit.

- ``pose``: inferência YOLO26 Pose (CUDA) → contrato ``pose.v1``. Sem fallback silencioso.
- ``legacy_adapter``: ``pose.v1`` → formato de landmarks do legado, com as mesmas sínteses.
- ``motion``: pilares biomecânicos (alvo, fumikomi, postura, zanshin), Python puro.

Inferência (o que o modelo viu) e interpretação técnica (o que isso significa no Kendo)
ficam em módulos separados.
"""

__version__ = "0.1.0"
