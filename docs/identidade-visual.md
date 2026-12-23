# Identidade visual do SenpAI: diretrizes

- **Fontes:** entregues pelo responsável:
  - *Manual e Sistema de Identidade Visual SenpAI*, v2.0 revisada, de 2026-12-20;
  - *Design Handoff & Guia de Implementação Front-end*, v2.1, de 2026-12-23: tokens, tipografia, ativos SVG e telas do site.
- **Decisão:** os PDFs não são versionados. Este documento guarda só as diretrizes (decisão do responsável em 2026-12-23).
- **Issues:** [#175](https://github.com/eduardozim/Senpai-MS/issues/175) (v2.0) e [#184](https://github.com/eduardozim/Senpai-MS/issues/184) (site v2.1).
- **Como foi aplicado:** [ADR 0015](adr/0015-identidade-visual-v2.md). Onde o sistema se afasta do manual, a ADR registra o motivo.

Cada item abaixo diz se já está no sistema (**aplicado**), se ainda falta (**pendente**) ou se ficou fora por decisão (**fora**).

## 1. Essência

- **Papel da marca:** o SenpAI conecta kendocas e professores pela análise de movimentos, treinos e lutas. Ajuda a revisar a execução técnica e a acompanhar a evolução. Tem a postura de um senpai (o colega mais graduado) e **nunca substitui o sensei**.
- **Arquétipo:** o parceiro veterano: disciplinado, acessível, observador e encorajador.
- **Chamada principal:** "Seu Kendo, visto em detalhes." **Aplicado** no site.
- **Assinatura institucional:** "Evolua no seu tempo." **Aplicada** no site.
- **Pronúncia:** "Sem-pái" ou "Senp-AI". A grafia é sempre `SenpAI`.
- **Registro do nome:** antes do lançamento público, conferir a disponibilidade no INPI e nas lojas de aplicativos. **Fora** do escopo técnico.

## 2. Cores

O manual exige o contraste do WCAG AA: 4,5:1 para texto e 3:1 para gráficos. Os tons que não passavam como texto foram ajustados na mesma família (ADR 0015, decisão 4).

| Nome | Hex | Papel no manual | No sistema |
| --- | --- | --- | --- |
| Índigo Aizome | `#1B2A4A` | primária: cabeçalhos, navegação, botões primários | `primaria` no tema claro; `superficie` no escuro. **Aplicado** |
| Carvão Sumi-ê | `#1E1E1E` | texto principal no claro, ícones e bordas | `texto` no tema claro. **Aplicado** |
| Washi Claro | `#F4F0E8` | fundo no claro; texto principal no escuro | `fundo` no claro; `texto` no escuro. **Aplicado** |
| Bambu Shinai | `#C8A97E` | destaque no escuro; no claro, só decoração (1,96:1) | `primaria` e `secundaria` no escuro; overlay. **Aplicado** |
| Bambu Escuro | `#806039` | acento acessível no claro: gráficos, rótulos e números secundários | `secundaria` no claro (links e foco). **Aplicado** |
| Madeira do Dojo | `#6E4C34` | apoio: texturas sutis, divisores | não usado. **Pendente**, sem uso previsto |
| Vermelhão Hanko | `#B83B2E` | selo e erro no claro; menos de 5% da tela | `aka` e `erro` no claro. **Aplicado** |
| Hanko Claro | `#E36B5E` | selo e erro no escuro | `aka` no escuro; o `erro` usa `#E8857A`, que passa em AA sobre as superfícies. **Aplicado** |

- **Superfícies do tema escuro:**
  - fundo `#101827`, cartões `#1B2A4A`, superfícies elevadas `#243656`;
  - texto `#F4F0E8`, texto secundário `#B6C2D5`;
  - menu `#131F34`, usado no cabeçalho do site;
  - bordas em Washi a 14% (`rgba(244, 240, 232, 0.14)`).
  
  **Aplicado.**
- **Superfícies do tema claro (handoff v2.1):**
  - fundo Washi `#F4F0E8`, cartões e menu em branco `#FFFFFF`;
  - texto secundário `#4A4A4A`, bordas `#D6CFC2`.
  
  **Aplicado** (ADR 0015, decisão 9).
- **Raios (handoff v2.1):** 8 px, 12 px e 20 px, e pílula nos botões de chamada. Largura máxima do conteúdo do site: 1200 px. **Aplicado.**
- **Estados:** sucesso, atenção, erro, informação, processamento e neutro. Sempre com **cor, texto e ícone**, nunca só a cor. O componente `Estado` do `packages/ui` segue essa regra. **Aplicado.** Os valores ajustados para AA estão na ADR 0015.
- **Uso de cada estado:**
  - **sucesso:** sessão concluída, evolução confirmada;
  - **atenção:** aspecto técnico a revisar no próximo treino;
  - **erro:** falha na gravação, perda de quadro, erro de processamento;
  - **informação:** dicas de uso e explicação de métricas;
  - **processamento:** análise em andamento;
  - **neutro:** metadados secundários e estados desabilitados.

## 3. Tipografia

- **Sora 600/700:** títulos, display e métricas em destaque. **Aplicada** nos títulos.
- **Inter 400/500/600:** interface e corpo. **Aplicada.**
  - Algarismos de largura fixa (`tabular-nums`) em cronômetros e medidas. **Aplicado** em tabelas e datas; nos outros números, **pendente** caso a caso.
- **Noto Sans JP:** interface em japonês. **Aplicada**, também nos títulos, porque a Sora não tem glifos japoneses.
- **Noto Serif JP:** só para acentos editoriais e termos japoneses de etiqueta. **Fora**, por enquanto. O handoff a carrega do Google Fonts; o projeto serve as fontes pelos próprios pacotes, sem CDN, por causa da CSP e da privacidade do visitante.
- **Separador decimal pelo idioma:** vírgula em português, ponto em inglês (PT 94,2%, EN 94.2%). **Aplicado** no site e no sistema (#189, D2). No sistema, o número sai do mesmo `toFixed` de antes e só os separadores seguem o idioma, para não mudar a precisão nem o arredondamento mostrados.
- **Escala do site (handoff v2.1):** **aplicada.**
  - Display (título da abertura): Sora 700, `clamp(2.25rem, 4vw, 3.25rem)`, entrelinha 1,1.
  - H2 de seção: Sora 600, 28 px. H3 de cartão: Sora 600, 18 px.
  - Corpo: Inter 400, 16 px, entrelinha 1,6.
  - Números tabulares obrigatórios em métricas e cronômetros.
- **Escala do app (manual v2.0):** display de 32 a 44 px, H1 24 px, H2 18 px, corpo de 14 a 16 px, legenda 12 px. Respeitar o aumento de fonte do sistema (Dynamic Type no iOS, escala do Android) sem cortar botões ou cartões.

## 4. Logotipo

O emblema une a pincelada circular (sumi-ê) e o shinai na diagonal. Quanto menor o tamanho, mais simples a versão:

| Versão | Composição | Uso |
| --- | --- | --- |
| Institucional | composição completa com o nome `SenpAI` | apresentações e divulgação |
| Horizontal | símbolo simplificado ao lado do nome | cabeçalho do sistema e do site |
| Compacta | círculo, shinai e poucos nós | ícone do app (48 × 48 dp) e menu recolhido |
| Micro | só o círculo e o shinai, **sem hanko** | favicon de 16 a 32 px |
| Monocromática | formas essenciais em uma cor (Índigo ou Washi) | bordado, serigrafia, impressão |
| Marca-d'água | símbolo discreto, com opacidade reduzida | vídeos exportados e relatórios |

- **Nome:** "Senp" em Índigo `#1B2A4A` no claro e Washi `#F4F0E8` no escuro; "AI" em Bambu (`#806039` no claro, `#C8A97E` no escuro).
- **Arquivos por lugar (handoff v2.1):**

  | Lugar | Arquivo | Situação |
  | --- | --- | --- |
  | favicon, 16 e 32 px | `senpai-icon-micro-favicon.svg`: círculo e shinai, sem nós | **aplicado** no site e no sistema |
  | cabeçalho do site, 32 px | `senpai-icon-transparente.svg` com o nome | **aplicado** (ADR 0015, decisão 9) |
  | cabeçalho do sistema | versão micro com o nome | **aplicado** (ADR 0015, decisão 8) |
  | ícone do app e manifesto PWA | `senpai-icon-escuro.svg`, 512 px, fundo Índigo | **fora**: o site não é instalável; fica para o SenpAI Mobile |

- **Selo hanko:** é a assinatura nas dicas e na conclusão das sessões. Nunca abaixo de 24 px; em ícones e favicons, usar os SVGs sem o selo. Antes de publicar, o kanji precisa ser validado por alguém com leitura fluente em japonês, e a legibilidade precisa ser testada em 24 e 32 px. **Fora** até essa validação (#182).

## 5. Overlay de postura sobre o vídeo

- **Linhas:** Bambu Shinai `#C8A97E`, com pelo menos 2 dp e contorno `#101827` a 60%, para aparecer no piso claro do dojo e no keikogi escuro. **Aplicado**, com a espessura medida na tela (ADR 0015, decisão 7).
- **Medição, avaliação e confiança separadas:** nunca mostrar um número solto, como "78°" ou "94,2%", sem dizer a articulação, o eixo, o momento do golpe e o período de comparação. Isso segue a regra do projeto de não confundir a confiança da pose com a qualidade técnica.
- **Baixa confiança:** o manual pede linha pontilhada e ícone de alerta em âmbar quando houver oclusão pelo bogu ou pelo braço, pouca luz, enquadramento parcial ou vários praticantes no quadro. O handoff v2.1 detalha: traço `6 4` e selo âmbar `#916000`. **Aplicado** no player (#187; ADR 0015, decisão 10):
  - a ligação sai tracejada quando um dos pontos tem confiança entre 0,20 e 0,50;
  - abaixo de 0,20 o ponto continua sem aparecer, como na análise;
  - nos quadros com trecho tracejado, aparece o estado de atenção "Baixa confiança em parte do esqueleto", e uma legenda fixa explica a linha;
  - o limiar de 0,50 é provisório e deve ser calibrado com vídeos reais autorizados (#24);
  - vários praticantes no quadro, outra causa citada pelo manual, ainda não é sinalizado e pede proposta própria.
- **Velocidade:** em m/s, só quando a calibração da câmera permitir uma estimativa confiável. As casas decimais seguem a precisão real do modelo. O sistema ainda não mostra velocidade.
- **Privacidade no dojo:** consentimento explícito para gravar, com atenção aos menores de idade e processamento local. Já é regra do sistema: a pose roda no navegador, e há consentimento e responsável pelo menor (F06-07c1). O handoff v2.1 pede também um aviso de consentimento e proteção de menores nas telas de cadastro e login: **aplicado** (#189, D1). O aviso só informa regras que o sistema já cumpre; não é um consentimento novo, não tem caixa de marcar e não cita termo nem lei. No cadastro aparece completo; no login, numa linha.

## 6. Tom de voz

- Ligar a medição à evidência e indicar a conversa com o sensei.
- Exemplo do manual: "Boa velocidade no avanço. Em 8 das 12 execuções, o pé esquerdo demorou a se recuperar após o golpe. Reveja esses trechos em câmera lenta e converse com seu sensei sobre a recuperação do pé no próximo treino."
- O exemplo mostra o formato, não dados reais.
- **Métricas no site de divulgação:** podem aparecer como exemplo das capacidades do sistema, para apresentar o produto (decisão do responsável em 2026-12-23). Regras:
  - sempre com o rótulo "Exemplo ilustrativo" à vista;
  - só com critérios que o sistema mede (por exemplo, postura e sincronia do fumikomi), nunca velocidade, inclinação ou cadência, que ele não mede;
  - imagens de divulgação geradas para demonstração não são resultados do sistema.
- **No sistema, os resultados mostrados são sempre os medidos.** Nenhuma métrica de mockup entra numa tela de resultado.

## 7. Plano de validação do manual

| Prioridade | Entrega | Como verificar | Situação |
| --- | --- | --- | --- |
| Crítica | contraste e overlay sobre vídeo real | testar em piso claro, keikogi escuro e movimentos rápidos | **pendente**: depende de vídeos autorizados (#24) |
| Crítica | simplificação do logo e teste do hanko | kanji validado por leitor fluente; versões em 16, 24, 32 px e 48 dp | **pendente** (parte b; hanko fora) |
| Alta | validação com usuários reais | testes com iniciantes, graduados e senseis | **pendente** |
| Alta | componentes e i18n | estados de erro, carregamento, hover e foco; PT, EN e JA | **em parte**: estados aplicados; tradução depois dos testes finais (F11) |

- **Tradução da abertura do site:** o título e a assinatura em inglês e japonês aguardam revisão de alguém fluente, que o responsável vai providenciar.

## 8. Site (handoff v2.1)

- **Cabeçalho:** fixo no topo, com 72 px de altura, fundo `menu` com leve transparência e borda inferior, e a navegação entre Tecnologia, Metodologia e Dojo, com a página aberta sublinhada em Vermelhão Hanko. **Aplicado.**
- **Abertura em duas colunas:** **aplicada.**
  - À esquerda: o marcador "01 / SenpAI Training" em Vermelhão Hanko, o título, o texto, o botão pílula "Começar agora" (leva ao cadastro do sistema) e a assinatura.
  - À direita: um celular inclinado (`perspective(1000px) rotateY(-8deg)`) com a ilustração do dojo, e por cima um cartão de telemetria marcado como "Exemplo ilustrativo".
- **Imagem editorial:** o handoff mostra uma foto de dojo tradicional com um kendoka em chudan-no-kamae. O site usa uma ilustração vetorial da mesma cena, com o esqueleto de pose nas cores do overlay. Não é uma foto, e não é um resultado do sistema.
- **Páginas Tecnologia, Metodologia e Dojo:** **aplicadas** (#184, segunda entrega). Cada uma abre com um marcador numerado (02, 03 e 04), como a página inicial.
  - **Tecnologia:** o player aparece sempre no tema escuro, com o overlay, as pernas tracejadas como trecho de baixa confiança, o selo âmbar e o painel que separa medição, avaliação, confiança e a dica do SenpAI. Tudo como exemplo ilustrativo; o player real desenha a linha tracejada desde a #187.
  - **Dojo:** cartões de resumo com números tabulares, um gráfico semanal e a faixa de privacidade sobre gravação e menores de idade. O handoff pedia "velocidade do suburi"; o gráfico mostra a parte dos golpes com postura válida, que o sistema mede. O gráfico tem uma tabela com os mesmos números para leitor de tela.
  - **Metodologia:** compara o apoio do SenpAI com o papel do sensei. A coluna do SenpAI lista os critérios que o sistema avalia: impacto no alvo, sincronia do fumikomi, postura, zanshin físico, hasuji e seme. A coluna do dojo fica com maai, kiai, etiqueta, a atitude mental do zanshin e a decisão dos shinpans.
- **Desvios do handoff:** fontes sem Google Fonts; tons ajustados para AA da ADR 0015; tema escuro pela classe `.dark`, não por `data-theme`. Os motivos estão na ADR 0015, decisão 9.
