# services/vision-worker

Worker de visão (CUDA): executa YOLO26 Pose e emite keypoints no formato de `packages/contracts`.

Regras:
- não decide pontos;
- não troca de modelo silenciosamente: se o modelo pedido não carregar, falha com erro explícito.

Estado: vazio, aguardando a fase correspondente.
