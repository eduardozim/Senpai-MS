# ADR 0003: dados de origem externa, treinamento e retenção de vídeos

- **Situação:** aceita; a tabela de pesos por Dan foi aprovada no adendo de 2026-12-26, e a busca e o download de vídeos, no de 2026-12-28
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

## Adendo de 2026-12-26: pesos por Dan e descarte depois da revisão (F09-01, [#276](https://github.com/eduardozim/Senpai-MS/issues/276))

Decisões LB3 e LB5, aprovadas pelo responsável em 2026-12-26. O plano completo está em [F09-laboratorio-ia.md](../F09-laboratorio-ia.md).

**Tabela de pesos, versão 1** (completa a decisão 2, item 3):

| Graduação do revisor | Peso no treino |
| --- | --- |
| 2º Dan ou mais | o número do Dan (2º = 2, 3º = 3, 4º = 4 e assim por diante) |
| 1º Dan, Kyu, sem graduação ou não informada | não alimenta o treino |

- Vale a graduação no momento da revisão.
- O peso de 4,5 que o legado dava aos árbitros (shinpan) não é adotado.
- Mudar a tabela cria outra versão, com nova aprovação.

**Descarte dos vídeos de treino** (ajusta a decisão 3): o vídeo fica na pasta do responsável até a revisão dos golpes terminar, e não só até a extração das poses, porque o revisor precisa assistir ao golpe. O descarte exige a confirmação do responsável, e o sistema não apaga o vídeo sozinho. O resto da decisão 3 não muda.

## Adendo de 2026-12-28: busca e download de vídeos (F09, [#299](https://github.com/eduardozim/Senpai-MS/issues/299))

Decisões do responsável, aprovadas em 2026-12-28. O plano completo está em [F09-laboratorio-ia.md](../F09-laboratorio-ia.md).

- **Busca e download automáticos:** o sistema pode procurar vídeos no YouTube e baixar os dos canais que o responsável autorizar. Um canal encontrado sem autorização só gera um aviso: nada dele é baixado nem treina.
- **Risco aceito:** os termos do YouTube proíbem o download automatizado sem autorização do próprio YouTube, mesmo com a licença do dono do canal. O responsável foi avisado e aceitou esse risco. Se o YouTube recusar, o sistema para e avisa, sem insistir.
- **Autorização:** por canal, nos vídeos baixados, ou por pasta, nos vídeos que o responsável fornece. Sempre com quatro garantias: treino de IA, uso comercial, ausência de menores e autorização de todos os filmados. São declarações do responsável; o sistema não confere os documentos.
- **Licença Creative Commons:** não dispensa a autorização, porque não diz nada sobre menores nem sobre a imagem dos filmados.
- **Legado fora do treino:** os 774 vídeos da decisão 1 e o treinamento do legado não são usados na versão 1.0, porque a eficácia dele não foi comprovada na prática. Os registros continuam bloqueados; apagá-los exige proposta própria.

- **Conta para o download** (LJ1 a LJ7, no mesmo dia, depois de o YouTube recusar o teste sem conta): o coletor pode usar os cookies de uma conta separada, nunca a pessoal, cadastrada pelo responsável. Ficam cifrados, só saem para o coletor e só para baixar de canal autorizado. O coletor também pode se apresentar como os aplicativos que o legado usava. Vale só no sistema local; a F13 revê antes de publicar.
- **Vídeos do legado de um canal autorizado** (LI8): a autorização do canal também libera os vídeos dele que estão entre os 774. Substitui, nesse caso, a confirmação item a item da decisão 1.

A regra do item 4 da decisão 2 continua: só treina material licenciado para uso comercial ou próprio, com consentimento.
