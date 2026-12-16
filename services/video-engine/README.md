# services/video-engine

Leitura de vídeo do SenpAI, independente do motor de IA e do Streamlit. Usa só numpy e OpenCV.

| Módulo | Papel |
| --- | --- |
| `source` | Valida a origem (só arquivo local), abre o vídeo e mede os metadados (`probe`) |
| `reader` | Leitura em lote com prefetch numa thread, índice real e instante de cada frame, relatório da leitura (`VideoReader`, `read_all`) |
| `cancel` | Cancelamento cooperativo (`CancelToken`, `Cancelled`) |
| `features` | Envelope versionado para guardar features de um vídeo (`FeatureKey`, `encode`, `decode`, `file_sha256`), sem gravar em disco |

## Uso

```python
from senpai_video_engine import CancelToken, VideoReader

token = CancelToken()                      # outra thread pode chamar token.cancel()
with VideoReader("luta.mp4", batch_size=64, frame_step=1, cancel=token) as reader:
    for batch in reader.batches():         # lista de Frame(index, timestamp_ms, image)
        ...
report = reader.report                     # COMPLETO ou INCOMPLETO, fps medido, fps variável
```

- **Erros:** `VideoError.code` é estável (`origem_nao_local`, `arquivo_inexistente`, `arquivo_vazio`, `formato_nao_suportado`, `sem_frames`, `fps_indisponivel`, `instantes_invalidos`, `erro_de_leitura`). A mensagem não traz o caminho nem o nome do arquivo.
- **Cancelamento:** levanta `Cancelled(frames_read)`. A thread de leitura é aguardada e o arquivo é liberado.

## Mapeamento legado → novo

| Legado | Novo | Equivalência verificada |
| --- | --- | --- |
| `src/pipeline.py:43-152` (`AsyncVideoBatchReader`) | `reader.VideoReader` | diferencial: frames idênticos pixel a pixel com `frame_step` 1, 2 e 3 e lotes de 1, 5, 7 e 64; também em vídeo truncado |
| `src/utils/feature_cache.py` (cache em pickle) | `features` (envelope JSON) | **não portado** como cache: a gravação em disco fica para a F05 |

## Regras aprovadas em 2026-12-09

Registradas como adendo ao ADR 0001:

| # | Achado no legado | Aqui |
| --- | --- | --- |
| V1 | Sem fps no arquivo, assume 30; sem tamanho, 640x480. | Tamanho do primeiro frame; instantes do decodificador ou do fps do arquivo; sem nenhum dos dois, `fps_indisponivel`. |
| V2 | Número de frames e duração vêm do cabeçalho. | O relatório traz os frames lidos de fato; o cabeçalho é referência. |
| V3 | Vídeo truncado é analisado como completo; o erro da thread é guardado e nunca consultado. | `INCOMPLETO` com o motivo; erro da thread chega a quem lê. **Confirmado:** arquivo truncado com cabeçalho de 40 frames, 15 lidos, sem erro no legado. |
| V4 | Instante real dos frames ignorado. | Cada frame tem índice real e instante em ms; fps medido pelos instantes; fps variável sinalizado (intervalo mais de 10% longe da mediana). |
| V5 | Cancelamento entre lotes, thread não aguardada, `None` como resultado. | `CancelToken` checado a cada frame pela thread e a cada lote por quem lê; `Cancelled`; thread aguardada. |
| V6 | Aceita URLs (`http`, `rtsp`, `rtmp`). | Só arquivo local. |
| V7 | Cache em pickle, identificação fraca do vídeo, chave pelo nome do modelo, poses guardadas sem retenção. | Sem pickle; SHA-256 do arquivo inteiro e do modelo; recusa caminho e nome do arquivo; sem gravação até a F05. |
| V8 | Modo treino grava `annotated_tracks_cache.pkl` na pasta corrente. | Não portado. |
| V9 | Logs com caminho e nome do vídeo. | Nenhum log; erros sem caminho nem nome. |

V10 (placar por contagem de golpes, não sanbon-shobu) está registrado em `docs/F03-desacoplamento.md` e fica para a F07.

## Testes

```
cd services/video-engine
../../.venv-baseline/Scripts/python.exe -m pytest --cov
```

- **Resultado (2026-12-09):** 53 testes, 100% de cobertura em linhas e ramos. A suíte passou três vezes seguidas, para descartar falhas intermitentes nos testes com threads.
- **Vídeos de teste:** gerados com o OpenCV (AVI/MJPG) na pasta temporária do pytest, fora do repositório. Casos difíceis de produzir num arquivo (fps ausente, fps variável, erro no meio da leitura) usam um leitor simulado no lugar do `cv2.VideoCapture`.
- **Teste de mutação (2026-12-09):** 26 mutações. Todas foram detectadas depois de acrescentar 3 casos no limite (fps negativo, sondagem de 3 frames, parada da thread ao cancelar). Uma comparação redundante no envelope foi removida.

## Limitações

- Ainda não validado com vídeo real de celular (#24). No Windows, o instante dos frames depende do backend do OpenCV; os testes usam o backend FFmpeg dos pacotes do OpenCV.
- Rotação de vídeo de celular: não verificada.
