# ADR 0015: identidade visual v2.0 (paleta, estados e fontes)

- **Situação:** aceita (aprovada pelo responsável em 2026-12-22)
- **Data:** 2026-12-22
- **Decisão de:** responsável pelo produto.
- **Issue:** [#175](https://github.com/eduardozim/Senpai-MS/issues/175).
- **Substitui:** a paleta e as fontes da decisão Z2 da F07 (sumi, washi, aka e ai; Inter e Noto Sans JP). O resto da Z2 (tema claro, escuro ou do sistema; componentes escritos à mão) continua valendo.
- **Fonte:** *Plano de Identidade Visual SenpAI*, v2.0, de 2026-12-20 (PDF entregue pelo responsável e não versionado; as diretrizes estão em [identidade-visual.md](../identidade-visual.md)).

## Contexto

O manual v2.0 define a paleta (Washi, Sumi, Índigo Ai, Bambu Shinai, Bambu Escuro, Madeira e Hanko), os estados semânticos, a fonte Sora para títulos, o logo e o estilo do overlay de pose.

Conferido pela fórmula do WCAG 2.x, alguns tons do manual não passam no contraste AA (4,5:1) quando usados como texto:

| Tom do manual | Fundo | Contraste |
| --- | --- | --- |
| Neutro `#69717D` | Washi `#F4F0E8` | 4,34 |
| Hanko claro `#E36B5E` | `#1B2A4A` (cartões, tema escuro) | 4,42 |
| Sucesso, atenção, informação, processamento e neutro | `#101827` (fundo, tema escuro) | de 3,08 a 3,60 |

O Bambu Shinai `#C8A97E` sobre Washi dá 1,96: no tema claro, ele serve só para decoração.

## Decisões

1. **Paleta nos dois temas, em `packages/ui/src/estilos.css`.**
   - **Tema claro:** fundo Washi `#F4F0E8`, superfície `#FFFDF8`, elevada `#FFFFFF`, texto Sumi `#1E1E1E`.
   - **Tema escuro:** fundo `#101827`, superfície `#1B2A4A`, elevada `#243656`, texto Washi `#F4F0E8`, texto suave `#B6C2D5`.
2. **Papéis das cores.**
   - **`primaria`:** ações principais e aba ativa. Índigo `#1B2A4A` com texto Washi no claro; Bambu Shinai `#C8A97E` com texto `#101827` no escuro.
   - **`secundaria`:** links, contorno de foco e faixa de ambiente. Bambu Escuro `#806039` no claro; Bambu Shinai no escuro.
   - **`aka`:** o lado vermelho do kendo, em Hanko (`#B83B2E` no claro, `#E36B5E` no escuro). Não é usado como estado.
   - **`video` e `video-texto`:** fundo do vídeo e dos rótulos sobre ele, `#101827` e `#F4F0E8` nos dois temas.
   - O antigo `destaque` sai. Os botões e as abas passam para `primaria`, os alertas para `erro` e o AKA para `aka`.
3. **Estados semânticos com cor, ícone e texto.**
   - Os estados são sucesso, atenção, erro, informação, processamento e neutro.
   - O componente `Estado` do `packages/ui` sempre mostra os três juntos. O ícone é decorativo (`aria-hidden`), e o leitor de tela ouve o texto.
   - O processamento gira só quando a pessoa não pediu redução de movimento (`motion-safe`).
4. **Tons ajustados para AA, na mesma família de cor.** Os tons que falham foram escurecidos (claro) ou clareados (escuro), em passos de luminosidade, sem mudar matiz e saturação:

   | Papel | Manual | Tema claro | Tema escuro |
   | --- | --- | --- | --- |
   | Sucesso | `#39735A` | `#39735A` | `#60B08D` |
   | Atenção | `#916000` | `#916000` | `#DB9100` |
   | Erro (Hanko) | `#B83B2E` | `#B83B2E` | `#E8857A` |
   | Informação | `#286D89` | `#286D89` | `#54AACD` |
   | Processamento | `#38568A` | `#38568A` | `#87A1CE` |
   | Neutro | `#69717D` | `#646C77` | `#9AA1AA` |

   - Cada tom passa em 4,5:1 sobre o fundo, a superfície e a elevada do próprio tema.
   - O teste `packages/ui/tests/contraste.test.ts` confere todos os pares de texto: texto, texto suave, links e estados sobre os três fundos, e o texto de cada cor de preenchimento (`primaria`, `secundaria`, `aka`).
5. **Fontes.**
   - Sora 600 e 700 nos títulos (`h1` a `h3`), pela dependência `@fontsource/sora` 5.3.1, licença OFL-1.1, sem CDN.
   - Inter continua no texto.
   - Sora não tem glifos japoneses: em japonês, os títulos ficam na Noto Sans JP.
   - Tabelas, `<time>` e `<data>` usam algarismos de largura fixa (`tabular-nums`).
6. **Séries dos gráficos.** As quatro cores das séries do painel (F07-07c) não mudam. No tema escuro, conferidas de novo contra a superfície nova `#1B2A4A`, passaram em todas as verificações do validador de paleta: faixa de luminosidade, croma, separação para daltonismo, visão normal e contraste de 3:1.
7. **Overlay do esqueleto e abertura do site (parte c, aprovada em 2026-12-23).**
   - **Overlay:** linhas e pontos em Bambu Shinai `#C8A97E`, sobre um contorno `#101827` a 60%, iguais nos dois temas. As cores e as espessuras ficam num lugar só, `packages/ui/src/overlay.ts`, usado pelo player e pela ilustração do site.
   - **Espessura na tela:** a linha tem 2,5 px e o contorno 5 px, medidos na tela. O canvas do player tem o tamanho do vídeo e aparece em outro tamanho. Antes, a linha de 2,5 px de um vídeo de 1920 px exibido com 800 px ficava com cerca de 1 px. Agora a espessura é multiplicada pela escala entre o canvas e a tela, medida de novo quando o player muda de tamanho.
   - **Não muda:** quais pontos aparecem, o limiar de confiança e as ligações entre os pontos.
   - **Abertura do site:**
     - o título passa a ser "Seu Kendo, visto em detalhes.";
     - o parágrafo passa a incluir a mensagem do título antigo, "mostra o que foi medido e o que não deu para medir";
     - a assinatura "Evolua no seu tempo." vem logo abaixo, na cor `secundaria`, em Sora.
   - **Inglês e japonês:** só o título e a assinatura da abertura foram traduzidos: "See your Kendo in detail." / "Evolve at your own pace." e 「あなたの剣道を、細部まで。」/「自分のペースで上達しよう。」. O resto do site nesses idiomas continua em branco e cai no português (decisão Z3). As traduções precisam da revisão de alguém fluente.
   - **Teste:** o Bambu Shinai sobre o fundo do vídeo dá 7,98:1, acima do mínimo de 3:1 para gráficos.

8. **Marca (parte b, aprovada em 2026-12-23).**
   - **Arquivos:** os ícones SVG entregues pelo responsável (`SenpAI_Icones_SVG.zip`: claro, escuro, transparente e micro). Nenhum tem o selo hanko, script ou referência externa.
   - **Cabeçalho do site e do sistema:** o componente `Marca` usa a versão micro (pincelada circular e shinai), com 32 px. Os nós e as cruzes da versão completa não se leem nesse tamanho. O círculo usa o token `--marca` (Índigo `#1B2A4A` no claro, Washi `#F4F0E8` no escuro), conferido acima de 3:1 sobre o fundo e a superfície. O shinai fica em Bambu Shinai com os detalhes em Índigo, como no arquivo.
   - **Nome:** "Senp" na cor do texto e "AI" em `secundaria` (Bambu), em Sora. O texto continua sendo `SenpAI`.
   - **Favicon:** a versão micro, igual no site e no sistema, com o círculo em Washi quando a aba do navegador está no tema escuro (`prefers-color-scheme`).
   - **Observado nas capturas:** em 16 px, o círculo fica fino e o shinai vira um traço; o símbolo é reconhecível, mas com pouca definição. No cabeçalho escuro, os detalhes Índigo do shinai somem no fundo Índigo, e o Bambu continua visível. Uma versão micro simplificada para 16 px pede um arquivo novo do responsável (item crítico do plano de validação do manual).
   - **Ícones de 512 px (claro e escuro):** não entram no site, que não tem ícone de app instalável. Ficam para o app SenpAI Mobile, combinado com a trilha mobile.

9. **Site pelo handoff v2.1 (aprovado em 2026-12-23, #184).**
   - **Tokens novos ou alterados:**
     - claro: `superficie` e `menu` em branco `#FFFFFF`, `texto-suave` `#4A4A4A`, `borda` `#D6CFC2`;
     - escuro: `menu` `#131F34`, `borda` em Washi a 14%;
     - raios de 8, 12 e 20 px;
     - `marca-detalhe`, a cor dos detalhes do shinai no símbolo, que no escuro passa a `#101827` para continuar visível sobre o menu.
     
     O teste de contraste passou com os valores novos.
   - **Cabeçalho do site:** fixo, com 72 px, e o símbolo completo (`senpai-icon-transparente.svg`, com os nós do bambu), como pede o handoff. O sistema continua com a versão micro (decisão 8). O nome "Senp" usa o token `--marca`.
   - **Abertura:** duas colunas, com o marcador "01 / SenpAI Training", o botão "Começar agora" para o cadastro do sistema e um celular inclinado com a ilustração do dojo e um cartão de telemetria.
   - **Métricas de exemplo no site:** permitidas pelo responsável como divulgação das capacidades do sistema. O cartão leva o rótulo "Exemplo ilustrativo" e só usa critérios que o sistema mede: postura (94,2%) e sincronia do fumikomi (−33 ms). Os números são formatados pelo idioma (vírgula em português, ponto em inglês). Nos resultados reais do sistema, inventar métricas continua proibido.
   - **Imagem editorial:** ilustração vetorial feita no código (`ilustracao-dojo.tsx`), no lugar da foto do handoff. Não carrega arquivo externo.
   - **Páginas Tecnologia, Metodologia e Dojo:** entradas próprias no build (`/tecnologia/`, `/metodologia/` e `/dojo/`), com a mesma CSP, conferidas pelo `conferir-dist`. O nginx do site já serve `$uri/index.html` e não muda. Os números das páginas são exemplos rotulados e usam só critérios avaliados pelo sistema. As seções que o handoff desenha sempre escuras (o player e o cartão do dojo) usam a classe `.dark` só nelas.
   - **Desvios do handoff:**
     - **Fontes:** continuam servidas pelos pacotes `@fontsource`, sem Google Fonts. O CDN exigiria abrir a CSP para outro domínio e entregaria o IP do visitante a terceiros. A Noto Serif JP fica fora.
     - **Cores:** os tons ajustados para AA da decisão 4 continuam valendo onde o handoff repete os tons do manual.
     - **Tema escuro:** continua pela classe `.dark`, já usada pelo seletor de tema e pelo sistema, e não por `data-theme`.

10. **Linha tracejada de baixa confiança no player (aprovada em 2026-12-23, #187).**
    - **Limiar só de exibição:** `CONFIANCA_BAIXA = 0.5`, em `apps/frontend/src/analise/keypoints.ts`. A ligação sai tracejada quando um dos dois pontos tem confiança abaixo dele.
    - **Não muda:** a `CONFIANCA_MINIMA` de 0,20 (regra do legado e do ai-engine), abaixo da qual o ponto não aparece; a análise; o modelo e os parâmetros de predição.
    - **Traço:** `OVERLAY.tracejado` (`6 4`), medido na tela como as espessuras, e usado também pela ilustração do site.
    - **Aviso:** nos quadros com trecho tracejado, o estado de atenção (cor, ícone e texto) aparece sobre o vídeo, com o tom do tema escuro. Uma legenda fixa abaixo do player explica a linha e lembra que a confiança não é a qualidade do golpe.
    - **Provisório:** o 0,50 não tem base empírica ainda. A calibração depende de vídeos reais autorizados (#24).
    - **Fora:** sinalizar vários praticantes no quadro, outra causa citada pelo manual.

## Fora desta decisão

- **Selo hanko:** fica fora até alguém com leitura fluente validar o kanji e a legibilidade ser testada em 16, 24 e 32 px.
- **Aviso de privacidade no cadastro e no login, e separador decimal pelo idioma no sistema:** propostas separadas.
- **Métricas dos mockups nos resultados do sistema** (94,2% de Alinhamento, 78° de Postura, 9,8 m/s): não são métricas do produto. No site, só como exemplo rotulado (decisão 9).
- **Registro no INPI.**

## Consequências

- Todas as telas do site e do sistema mudam de cor nos dois temas. Nenhum texto, rota ou contrato muda.
- O desvio dos tons do manual fica registrado aqui. Se o manual for revisto, a tabela da decisão 4 é o ponto de partida.
- **Reverter:** voltar `estilos.css`, os componentes e o teste de contraste ao estado anterior e tirar `@fontsource/sora`. Não há dado nem migração envolvidos.
