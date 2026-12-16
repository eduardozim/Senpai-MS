# yolo26n-pose

Os pesos **não** são versionados no Git (ver `.gitignore`). O arquivo `manifest.json` desta pasta traz os mesmos dados em formato legível por máquina; as ferramentas de `tools/model` (`torch_pose.py`, a referência PyTorch em CPU) o usam para verificar os pesos. O `services/ai-engine` não carrega mais o modelo (ADR 0006, #83). Para obtê-los:

```
curl -L -o models/pose/yolo26/yolo26n-pose.pt https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo26n-pose.pt
sha256sum models/pose/yolo26/yolo26n-pose.pt
```

| Campo | Valor |
| --- | --- |
| Arquivo | `yolo26n-pose.pt` |
| Origem | release oficial Ultralytics `v8.4.0` |
| SHA-256 | `eb3bb8268828aeaf515cec23a4bfafd793944a86fe9af94ba7823609c14522a9` |
| Tamanho | 7.878.574 bytes |
| Arquitetura | `yolo26n-pose.yaml`, cabeça `Pose26`, 3.679.464 parâmetros |
| Keypoints | 17 × (x, y, conf) — COCO |
| Verificado com | ultralytics 8.4.230, torch 2.14.1+cu126, RTX 4050 Laptop (6 GB), inferência em `cuda:0` |
| Verificado em | 2026-12-08 (F01-01) |

## Exportação em ONNX (F04-02)

| Campo | Valor |
| --- | --- |
| Arquivo | `yolo26n-pose.onnx` (fora do Git) |
| SHA-256 | `548425b9ff54966223a70570dbde50a944d4ae00e67a1a7040e978b8dceadea8` |
| Tamanho | 12.411.211 bytes |
| Parâmetros | opset 17, entrada dinâmica (lado maior 640, múltiplo de 32, como o `ai-engine`), FP32, grafo simplificado, cabeça tradicional (NMS fora do grafo) |
| Gerado por | `tools/model/export_onnx.py` (ver `docs/SETUP.md`, seção 11) |
| Verificado em | 2026-12-11, contra o PyTorch em CPU (`tools/model/compare_onnx.py`) |

O manifesto guarda esses dados no bloco `exports.onnx`.

**Licença:** AGPL-3.0 (Ultralytics), que vale também para o `.onnx` derivado. O uso em SaaS depende de decisão pendente (achado A5, #5). A POC da F04 usa o modelo só localmente (decisão D3).
