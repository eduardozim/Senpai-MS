# Critérios de aceite e evidências

> Fonte: `Senpai_AI_1.0_Kit_Vibe_Coding.pdf`, v1.0 de 07/12/2026, seção “Critérios de aceite e evidências”. O texto abaixo é transcrição fiel do kit, só reformatada em Markdown. Decisões aprovadas posteriormente ficam em `docs/adr/` e na seção “Notas do projeto”, quando houver.

## Gates obrigatórios

Cada fase termina com relatório de escopo, requisitos/issue, alterações aprovadas, commit, testes executados e resultados, evidências, riscos residuais, rollback e decisão solicitada. Nenhuma aprovação presumida; não iniciar fase seguinte sem aceite. Falha ou teste não executado deve ser marcado como pendente, não como aprovado.

## Matriz de aceite

- AC-01 (PR-01/10): inventário completo do legado com caminhos e linhas; branch preservada; rastreabilidade de cada funcionalidade; comparação Streamlit versus nova solução com vídeos de referência.
- AC-02 (PR-02): arquivo, webcam, RTSP, OBS, WebRTC e smartphone testados conforme matriz de fontes; 1–4 câmeras; reconexão, cancelamento, perda de frames e backpressure; seleção automática WebGPU/CUDA e indicação de fallback; teste em Windows/Linux/macOS conforme compatibilidade real.
- AC-03 (PR-03): Lutas e Treinos completos, dashboard com dados reais, timeline e overlays alinhados ao timestamp, tema do SO, idiomas PT/EN/JA e menu retrátil; testes E2E de fluxos e estados de falha.
- AC-04 (PR-04/05): MFA, cadastro/convite, vínculos de dojo, papéis, isolamento entre dois dojos, compartilhamento revogável, auditoria e casos de menores; testes de acesso permitido/negado, exportação/exclusão e consentimento.
- AC-05 (PR-06): importação repetida sem duplicatas; contagens, checksums/validação de campos, relatório de rejeições, reconciliação e rollback demonstrados; arquivos grandes em object storage; exportações verificadas.
- AC-06 (PR-07): dataset anotado de referência; equivalência entre legado, CUDA e WebGPU dentro de tolerâncias previamente aprovadas; tracking, troca de identidade, sincronização, fusão sem duplicidade, revisão humana e reprocessamento sem sobrescrita.
- AC-07 (PR-08): rotulagem, import/export, experimentos e retreinamento; registro de dataset/versões/consentimento; aprovação e rollback de modelo; ausência de vazamento entre conjuntos de dados.
- AC-08 (PR-09): Compose e Kubernetes local com smoke tests; GPU detectada ou limitação demonstrada; testes concorrentes e política de admissão, métricas, alertas, restauração, rollback; Terraform validado e plano revisado sem criar recursos pagos; portabilidade demonstrada dentro do ambiente disponível.
- AC-09 (PR-05/09): quotas configuráveis e enforce no backend, consumo por dojo/usuário, estimativas rotuladas, alertas, retenção e limites de concorrência; sem cobrança real não autorizada.
- AC-10 (PR-10): cobertura geral >=80% e todos os cenários críticos mapeados cobertos; lint, tipos, testes unitários, integração, E2E, regressão, segurança, carga, benchmarks e revisão automatizada. Documentação técnica, API, manual de usuário, guia administrativo e runbooks entregues.

## Protocolo de benchmark

Registrar hardware, VRAM real, drivers, navegador, runtime, versão do modelo/regras, resolução, codec, FPS de entrada, número de câmeras, duração, concorrência e configuração. Medir FPS efetivo, latência p50/p95, tempo total, frames perdidos, RAM/VRAM quando disponível, taxa de erros e métricas de qualidade (pose, tracking e golpes conforme referência). Separar aquecimento e repetições; guardar resultados brutos. Definir metas numéricas e tolerâncias após baseline e aprovação, sem inventar valores. Comparar modos com mesma entrada e condições documentadas. Falta de hardware ou navegador é bloqueio explícito, não teste aprovado.
