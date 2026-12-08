# ADR 0003: dados de origem externa, treinamento e retenção de vídeos

- **Situação:** aceita (a tabela de pesos por Dan está pendente)
- **Data:** 2026-12-08
- **Decisão de:** responsável pelo produto.
- **Issues:** #7, #8 e #24.

## Contexto

- **#7:** o legado cataloga 774 vídeos do YouTube sem licença registrada (`data/internet/catalogo.json`, `licenca=None`). Desses, 87 foram baixados e alimentam 87 rótulos do `label_bank`.
- **#8:** o `feedback_dataset` está desbalanceado: 1.180 falsos positivos contra 32 verdadeiros positivos, com revisores só de 2º e 3º Dan. O Golden Benchmark tem 9 itens sintéticos e nenhum vídeo.
- **#24:** a baseline ponta a ponta precisa de vídeos de Kendo autorizados.
- **Requisitos do kit:**
  - PR-05 exige consentimento de treino separado do serviço, rastreável e revogável.
  - PR-06 proíbe reter dados indefinidamente sem uma política aprovada.
  - PR-08 exige rastreabilidade e revisão humana.

## Decisões

### 1. Dados de origem internet no sistema novo (#7)

- A migração (Fase 05) importa esses registros com estes metadados:
  - origem `internet`;
  - licença `desconhecida`;
  - bloqueio para treino.
- Eles servem só como referência histórica.
- Nada é apagado do legado.
- O bloqueio só cai, item a item, se uma avaliação jurídica ou a licença registrada da fonte permitir.

### 2. Processo de treinamento (#8)

O treinamento será refeito mais adiante, na Fase 09. O processo aprovado é este:

1. **Pesquisa:** buscar documentos e vídeos na internet sobre os temas de Kendo. Cada fonte tem URL, data de acesso e licença registradas.
2. **Curadoria:** as dúvidas geradas pela pesquisa são revisadas por kendocas. Cada revisão registra o revisor e a graduação (Dan) dele.
3. **Peso por Dan:** quanto maior o Dan do revisor, maior o peso da revisão no treino. A tabela de pesos (Dan → peso) ainda **será aprovada** pelo responsável. Até lá, nenhum valor é assumido. A tabela será versionada como os perfis de regra (proposta seguida de aprovação).
4. **Separação de usos:**
   - Material da internet serve para pesquisa e para gerar dúvidas de curadoria.
   - **O treino do modelo** só usa material com licença compatível com uso comercial ou vídeos próprios com consentimento registrado.
   - Isso mantém o processo coerente com o PR-05 e com a decisão 1.
5. **Dados de treino do legado:** o `feedback_dataset` e o `label_bank` do legado ficam como histórico e não alimentam o treino novo. O Golden Benchmark sintético continua só como teste de regressão do código, não como métrica de qualidade.

### 3. Vídeos de referência e retenção (#24)

- Os vídeos fornecidos pelo responsável (próprios ou do dojo, com consentimento de quem aparece neles) são **privados**. Eles nunca vão para o Git nem para locais públicos.
- **Vídeos de treino:**
  - ficam no storage privado só até a extração dos dados necessários (keypoints e eventos);
  - depois são **descartados**;
  - restam o hash do vídeo, os dados extraídos, o registro de consentimento e o registro do descarte.
- **Conjunto de referência:**
  - um conjunto pequeno, separado, fica guardado privado e criptografado, fora do Git, **até a homologação (Fase 11)**;
  - motivo: as comparações legado × CUDA × WebGPU (Fases 04 e 11, AC-06) precisam reprocessar os mesmos quadros;
  - depois da homologação, ele é descartado da mesma forma.
- Cada vídeo tem um manifesto no Git, com ID, hash, origem, licença ou consentimento, finalidade e prazo de descarte. O manifesto nunca contém o vídeo nem dados pessoais.

## Consequências

- O treino novo depende de material licenciado ou próprio. A quantidade disponível pode limitar o retreinamento até haver vídeos suficientes.
- O descarte exige que a extração esteja correta antes de apagar o vídeo. Reprocessar um vídeo de treino com um modelo novo só é possível com o conjunto de referência ou com novo envio do vídeo.
- **Pendências:**
  - a tabela de pesos por Dan;
  - o local de armazenamento privado: MinIO local na Fase 02; nuvem só com aprovação;
  - a avaliação jurídica das fontes da internet.
