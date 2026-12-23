# Identidade visual do SenpAI: diretrizes

- **Fonte:** *Manual e Sistema de Identidade Visual SenpAI*, v2.0 revisada, de 2026-12-20, entregue pelo responsável.
- **Decisão:** o PDF não é versionado. Este documento guarda só as diretrizes (decisão do responsável em 2026-12-23).
- **Issue:** [#175](https://github.com/eduardozim/Senpai-MS/issues/175).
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
  - menu `#131F34`, que ainda não é usado.
  
  **Aplicado.**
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
- **Noto Serif JP:** só para acentos editoriais e termos japoneses de etiqueta. **Fora**, por enquanto.
- **Separador decimal pelo idioma:** vírgula em português, ponto em inglês. **Pendente:** hoje o sistema mostra o ponto em todos os idiomas.
- **Escala de referência:** display de 32 a 44 px, H1 24 px, H2 18 px, corpo de 14 a 16 px, legenda 12 px. Respeitar o aumento de fonte do sistema (Dynamic Type no iOS, escala do Android) sem cortar botões ou cartões.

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

- **Nome:** "Senp" na cor do texto e "AI" em Bambu.
- **Selo hanko:** é a assinatura nas dicas e na conclusão das sessões. Antes de publicar, o kanji precisa ser validado por alguém com leitura fluente em japonês, e a legibilidade precisa ser testada em 16, 24 e 32 px. **Fora** até essa validação. Até lá, valem as versões sem o selo.
- **Situação:** **pendente**, na parte b da #175.

## 5. Overlay de postura sobre o vídeo

- **Linhas:** Bambu Shinai `#C8A97E`, com pelo menos 2 dp e contorno `#101827` a 60%, para aparecer no piso claro do dojo e no keikogi escuro. **Aplicado**, com a espessura medida na tela (ADR 0015, decisão 7).
- **Medição, avaliação e confiança separadas:** nunca mostrar um número solto, como "78°" ou "94,2%", sem dizer a articulação, o eixo, o momento do golpe e o período de comparação. Isso segue a regra do projeto de não confundir a confiança da pose com a qualidade técnica.
- **Baixa confiança:** o manual pede linha pontilhada e ícone de alerta em âmbar quando houver oclusão pelo bogu ou pelo braço, pouca luz, enquadramento parcial ou vários praticantes no quadro. **Fora**, por enquanto (decisão do responsável em 2026-12-22).
- **Velocidade:** em m/s, só quando a calibração da câmera permitir uma estimativa confiável. As casas decimais seguem a precisão real do modelo. O sistema ainda não mostra velocidade.
- **Privacidade no dojo:** consentimento explícito para gravar, com atenção aos menores de idade e processamento local. Já é regra do sistema: a pose roda no navegador, e há consentimento e responsável pelo menor (F06-07c1).

## 6. Tom de voz

- Ligar a medição à evidência e indicar a conversa com o sensei.
- Exemplo do manual: "Boa velocidade no avanço. Em 8 das 12 execuções, o pé esquerdo demorou a se recuperar após o golpe. Reveja esses trechos em câmera lenta e converse com seu sensei sobre a recuperação do pé no próximo treino."
- O exemplo mostra o formato, não dados reais.
- **Não usar as métricas dos mockups do manual** (94,2% de alinhamento, 78° de postura, 9,8 m/s). Elas não são métricas do produto.

## 7. Plano de validação do manual

| Prioridade | Entrega | Como verificar | Situação |
| --- | --- | --- | --- |
| Crítica | contraste e overlay sobre vídeo real | testar em piso claro, keikogi escuro e movimentos rápidos | **pendente**: depende de vídeos autorizados (#24) |
| Crítica | simplificação do logo e teste do hanko | kanji validado por leitor fluente; versões em 16, 24, 32 px e 48 dp | **pendente** (parte b; hanko fora) |
| Alta | validação com usuários reais | testes com iniciantes, graduados e senseis | **pendente** |
| Alta | componentes e i18n | estados de erro, carregamento, hover e foco; PT, EN e JA | **em parte**: estados aplicados; tradução depois dos testes finais (F11) |

- **Tradução da abertura do site:** o título e a assinatura em inglês e japonês aguardam revisão de alguém fluente, que o responsável vai providenciar.
