# yolo26n-pose

Os pesos **não** são versionados no Git (ver `.gitignore`). O arquivo `manifest.json` desta pasta traz os mesmos dados em formato legível por máquina; o `services/ai-engine` o usa para verificar os pesos. Para obtê-los:

```
curl -L -o models/pose/yolo26/yolo26n-pose.pt https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26n-pose.pt
sha256sum models/pose/yolo26/yolo26n-pose.pt
```

| Campo | Valor |
|---|---|
| Arquivo | `yolo26n-pose.pt` |
| Origem | release oficial Ultralytics `v8.4.0` |
| SHA-256 | `eb3bb8268828aeaf515cec23a4bfafd793944a86fe9af94ba7823609c14522a9` |
| Tamanho | 7.878.574 bytes |
| Arquitetura | `yolo26n-pose.yaml`, cabeça `Pose26`, 3.679.464 parâmetros |
| Keypoints | 17 × (x, y, conf) — COCO |
| Verificado com | ultralytics 8.4.230, torch 2.14.1+cu126, RTX 4050 Laptop (6 GB), inferência em `cuda:0` |
| Verificado em | 2026-12-08 (F01-01) |

**Licença:** AGPL-3.0 (Ultralytics). O uso em SaaS depende de decisão pendente (achado A5).
