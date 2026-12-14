# ADR 0006: inferência só no navegador, com WebGPU e fallback para CPU

- **Situação:** aceita (decisão do responsável em 2026-12-11)
- **Data:** 2026-12-11
- **Decisão de:** responsável pelo produto.
- **Issue:** #63.

## Contexto

O kit prevê inferência híbrida:
- **PR-02:** "Inferência no navegador via WebGPU quando compatível, CUDA NVIDIA no servidor; seleção automática [...] com indicação do modo e motivo de fallback".
- **PR-09:** "Kubernetes local implementado e validado desde o início, incluindo POC GPU".
- **TECH_STACK:** "acesso CUDA em Docker e Kubernetes local", e "Browser sem WebGPU pode usar servidor CUDA autorizado; se indisponível, informar falha ou fila, sem inventar suporte CPU não aprovado".
- **AC-02, AC-06 e AC-08:** seleção WebGPU/CUDA, equivalência legado × CUDA × WebGPU e GPU detectada no Kubernetes.

Na F02-04, a GPU não chegou aos pods do Kubernetes do Docker Desktop no WSL, nem com o runtime padrão `nvidia` (achado E12 em [F02-fundacao.md](../F02-fundacao.md)). Diante das opções, o responsável decidiu, em 2026-12-11, manter a inferência só no navegador.

## Decisões

1. **Onde roda a pose:** só no navegador.
   - Usa WebGPU quando disponível.
   - Sem WebGPU, usa a CPU, por WebAssembly, também no navegador.
   - A tela mostra o modo em uso e o motivo do fallback.
2. **Sem inferência no servidor:** nem CUDA, nem CPU. O CUDA sai do roadmap do produto e também como referência de teste.
3. **Fallback para CPU aprovado:** revoga, só neste ponto, o "sem inventar suporte CPU não aprovado" do TECH_STACK.
4. **RTSP e OBS:** o navegador não lê essas fontes. Um gateway no servidor só repassa o vídeo ao navegador por WebRTC, sem processar pose.
5. **Regras de Kendo:** rodam no backend em Python.
   - O navegador envia só os pontos da pose, sem vídeo.
   - O backend aplica `kendo-rules` e os módulos que trabalham sobre os pontos: `tracking`, `strikes`, `sonkyo`, `reid`, `multimodal` e `pipeline`, do `services/ai-engine`.
6. **Equivalência (AC-06):** passa a ser legado × WebGPU × CPU.
   - O legado congelado continua como oráculo e roda só na máquina de desenvolvimento.
   - As tolerâncias serão propostas na F04, depois de medidas.
7. **O que deixa de valer no kit:** os trechos de PR-02, PR-09, TECH_STACK, AC-02, AC-06 e AC-08 que tratam de CUDA no servidor e de GPU em Docker e Kubernetes. O restante desses itens continua valendo. Os documentos do kit não são editados: este ADR prevalece nesses pontos.
8. **ADR 0005:** a decisão 5 (GPU no Kubernetes) fica substituída por este ADR.

## Pendências desta decisão

Cada item abaixo exige proposta e aprovação próprias, depois que a F04 entregar a pose no navegador:
- **Código CUDA do `services/ai-engine`:** remover o carregador estrito em CUDA (`pose.py`) e as dependências PyTorch/Ultralytics. Nada é apagado antes disso.
- **Imagem e Compose:** remover a imagem Docker com CUDA (PR #60) e a GPU do perfil `ai` do Compose (PR #61).
- **Formato do modelo:** converter o YOLO26 para ONNX (ou outro formato do navegador), com conferência de hash.

## Consequências

- **Desempenho em CPU:** não foi medido. Pode não chegar a tempo real com 1 a 4 câmeras. A F04 mede e informa, sem prometer.
- **Compatibilidade:** a conversão do YOLO26 para ONNX e os operadores no navegador ainda não foram validados. Essa é a POC da F04.
- **Licença:** distribuir o modelo e os pesos ao navegador do cliente exige verificar a licença do YOLO e dos pesos para SaaS comercial.
- **Privacidade:** o vídeo não precisa sair do cliente para a inferência. A persistência em armazenamento de objetos continua regida pelo PR-02 e pelo ADR 0003.
- **Infraestrutura:** o servidor não precisa de GPU. Docker, Kubernetes e a nuvem ficam mais simples e mais baratos.
- **Escopo:** máquinas sem WebGPU ficam limitadas à velocidade da CPU. Não há servidor de reserva.

## Atualização (2026-12-14)

As pendências acima foram concluídas, cada uma com aprovação própria:
- **Formato do modelo:** YOLO26 em ONNX, com SHA-256 no manifesto (F04-02, PR #70).
- **Código CUDA, imagem e Compose (#83):**
  - o carregador saiu do `services/ai-engine`, junto com a extra `cuda` e a marca `gpu`;
  - a referência PyTorch da decisão D1 da F04 foi para `tools/model/torch_pose.py`, só em CPU;
  - a imagem usa o lockfile do CI, sem torch;
  - o Compose não reserva GPU nem monta os pesos;
  - o Kubernetes não tem mais o volume do modelo.

O texto acima fica como registro da decisão de 2026-12-11.
