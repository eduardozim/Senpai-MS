/**
 * Medição da fonte RTSP com um celular real (F08-08d, #241; decisões N1 a N7; docs/SETUP.md, seção 18).
 *
 *   node tools/dev/medir-celular.mjs [--url http://localhost:5173] [--saida PASTA]
 *   node tools/dev/medir-celular.mjs --autoteste
 *
 * Abre o Chrome instalado com duas janelas: o sistema, que a pessoa opera (entrar na conta, adicionar o celular e
 * começar a luta ao vivo), e a tela de teste, que alterna entre claro e escuro a cada 2 a 3 s e que o celular filma.
 * Cada conexão WebRTC que recebe vídeo é uma rodada, com um JSON próprio na pasta de saída, regravado a cada 10 s.
 * Fechar a janela do sistema termina a medição.
 *
 * - **Atraso:** da troca na tela até a troca no vídeo recebido. "chegada" usa o `receiveTime`, o instante que o sistema
 *   dá ao quadro (W4), e "apresentacao" usa o instante previsto de exibição. Inclui a tela do computador, a câmera, o
 *   app, o Wi-Fi, o gateway e o navegador. A resolução é de 1 quadro do celular mais 1 quadro da tela. Um atraso maior
 *   que o tempo entre duas trocas não é medido.
 * - **Quadros e perdas:** `getStats` da conexão. As perdas entre o celular e o gateway não aparecem ali; elas aparecem
 *   nos intervalos entre os quadros.
 * - **Quedas:** do último quadro recebido até o aviso de fonte perdida na tela.
 *
 * O resultado não guarda imagem, endereço, senha nem token (N6): só números, o nome dos eventos e o protocolo do ICE.
 * `--autoteste` confere a medida do atraso, sem o sistema: um vídeo local com 0 e 300 ms de atraso acrescentado.
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

import { chromium } from "playwright";

const CONTRASTE_MINIMO = 30;
const AMOSTRAS_DE_NIVEL = 5;

// --- Cálculo ------------------------------------------------------------------------------------------------------

export function mediana(valores) {
  return percentil(valores, 0.5);
}

export function percentil(valores, p) {
  if (valores.length === 0) {
    return null;
  }
  const ordem = [...valores].sort((a, b) => a - b);
  return ordem[Math.min(ordem.length - 1, Math.max(0, Math.ceil(p * ordem.length) - 1))];
}

const resumo = (valores) => ({
  n: valores.length,
  minimo: arredondar(percentil(valores, 0)),
  p50: arredondar(mediana(valores)),
  p95: arredondar(percentil(valores, 0.95)),
  maximo: arredondar(percentil(valores, 1)),
});

const arredondar = (valor) => (valor === null ? null : Math.round(valor * 10) / 10);

/**
 * O atraso de cada troca, em ms. O nível inicial do vídeo é a mediana das últimas amostras antes da troca, e o final,
 * a das últimas antes da troca seguinte; o atraso vai até a primeira amostra além do meio. A troca sem contraste, na
 * direção errada ou com poucas amostras não conta.
 */
export function atrasos(trocas, quadros, campo) {
  const medidos = [];
  for (let i = 1; i + 1 < trocas.length; i++) {
    const { t, claro } = trocas[i];
    const antes = quadros.filter((q) => q[campo] >= trocas[i - 1].t && q[campo] < t);
    const trecho = quadros.filter((q) => q[campo] >= t && q[campo] < trocas[i + 1].t);
    if (Math.min(antes.length, trecho.length) < AMOSTRAS_DE_NIVEL * 2) {
      continue;
    }
    const inicio = mediana(antes.slice(-AMOSTRAS_DE_NIVEL).map((q) => q.luz));
    const fim = mediana(trecho.slice(-AMOSTRAS_DE_NIVEL).map((q) => q.luz));
    if ((claro ? fim - inicio : inicio - fim) < CONTRASTE_MINIMO) {
      continue;
    }
    const meio = (inicio + fim) / 2;
    const primeira = trecho.find((q) => (claro ? q.luz > meio : q.luz < meio));
    medidos.push(primeira[campo] - t);
  }
  return medidos;
}

/** O resumo de uma rodada. */
export function calcular(rodada, trocas) {
  const { quadros, estatisticas, eventos } = rodada;
  const inicio = quadros[0]?.chegada ?? rodada.inicio;
  const ultimo = quadros.at(-1)?.chegada ?? null;
  const daRodada = trocas.filter((t) => t.t >= inicio && (ultimo === null || t.t <= ultimo));
  const intervalos = quadros.slice(1).map((q, i) => q.chegada - quadros[i].chegada);
  const final = estatisticas.at(-1) ?? null;
  const aviso = eventos.find((e) => e.nome === "aviso-fonte-perdida");
  const duracaoS = ultimo === null ? 0 : (ultimo - inicio) / 1000;
  return {
    inicio: new Date(inicio).toISOString(),
    duracaoS: arredondar(duracaoS),
    video: final === null ? null : { largura: final.largura, altura: final.altura },
    // Depois de uma queda, a conexão não informa mais o par: vale o último conhecido.
    ice: estatisticas.findLast((e) => e.ice !== null)?.ice ?? null,
    atrasoMs: {
      trocas: Math.max(0, daRodada.length - 2),
      chegada: resumo(atrasos(daRodada, quadros, "chegada")),
      apresentacao: resumo(atrasos(daRodada, quadros, "apresentacao")),
    },
    quadros: {
      apresentados: quadros.length,
      fpsApresentado: duracaoS > 0 ? arredondar((quadros.length - 1) / duracaoS) : null,
      recebidos: final?.recebidos ?? null,
      decodificados: final?.decodificados ?? null,
      descartados: final?.descartados ?? null,
      pacotesRecebidos: final?.pacotesRecebidos ?? null,
      pacotesPerdidos: final?.pacotesPerdidos ?? null,
      travamentos: final?.travamentos ?? null,
      travadoS: final?.travadoS ?? null,
      bufferMedioMs: final?.bufferMedioMs ?? null,
    },
    intervalosMs: {
      ...resumo(intervalos),
      p99: arredondar(percentil(intervalos, 0.99)),
      acimaDe50: intervalos.filter((i) => i > 50).length,
      acimaDe100: intervalos.filter((i) => i > 100).length,
      acimaDe500: intervalos.filter((i) => i > 500).length,
    },
    queda: {
      doUltimoQuadroAoAvisoMs: aviso === undefined || ultimo === null ? null : arredondar(aviso.t - ultimo),
    },
    // O instante de cada evento, em segundos desde o primeiro quadro.
    eventos: eventos.map((e) => ({ nome: e.nome, s: arredondar((e.t - inicio) / 1000) })),
    // O fps e o buffer a cada minuto, para ver se mudam na rodada longa.
    porMinuto: porMinuto(quadros, inicio),
  };
}

function porMinuto(quadros, inicio) {
  const minutos = new Map();
  for (const q of quadros) {
    const m = Math.floor((q.chegada - inicio) / 60_000);
    minutos.set(m, (minutos.get(m) ?? 0) + 1);
  }
  return [...minutos].map(([minuto, n]) => ({ minuto, quadros: n }));
}

// --- Dentro das páginas -------------------------------------------------------------------------------------------

/** Instrumenta as conexões WebRTC da página. Roda antes do código do sistema e só observa. */
function observar(textoPerda) {
  const agora = () => performance.timeOrigin + performance.now();
  const dados = (window.__medicao = { rodadas: [] });
  const Original = window.RTCPeerConnection;
  if (Original === undefined) {
    return;
  }

  window.RTCPeerConnection = class extends Original {
    constructor(...args) {
      super(...args);
      this.addEventListener("track", ({ track }) => {
        if (track.kind === "video") {
          medir(this, track);
        }
      });
    }
  };

  function medir(conexao, trilha) {
    const rodada = { inicio: agora(), quadros: [], estatisticas: [], eventos: [], encerrada: false };
    dados.rodadas.push(rodada);
    const evento = (nome) => rodada.eventos.push({ nome, t: agora() });
    conexao.addEventListener("connectionstatechange", () => evento(`conexao-${conexao.connectionState}`));
    for (const nome of ["mute", "unmute", "ended"]) {
      trilha.addEventListener(nome, () => evento(`trilha-${nome}`));
    }

    // Um vídeo próprio, fora da área visível: o do sistema não é tocado.
    const video = document.createElement("video");
    video.muted = true;
    video.playsInline = true;
    video.style.cssText = "position:fixed;right:0;bottom:0;width:2px;height:2px;opacity:0.01;pointer-events:none";
    video.srcObject = new MediaStream([trilha]);
    document.documentElement.append(video);
    video.play().catch(() => evento("video-nao-tocou"));
    const canvas = document.createElement("canvas");
    canvas.width = 16;
    canvas.height = 9;
    const contexto = canvas.getContext("2d", { willReadFrequently: true });
    const quadro = (_, meta) => {
      if (rodada.encerrada) {
        return;
      }
      video.requestVideoFrameCallback(quadro);
      // Ao fechar a conexão, o Chrome entrega um último quadro vazio, sem `receiveTime`: não é um quadro da câmera.
      if (meta.receiveTime === undefined) {
        return;
      }
      // Só o meio da imagem, que a tela de teste deve ocupar.
      contexto.drawImage(video, meta.width / 4, meta.height / 4, meta.width / 2, meta.height / 2, 0, 0, 16, 9);
      const pixels = contexto.getImageData(0, 0, 16, 9).data;
      let luz = 0;
      for (let i = 0; i < pixels.length; i += 4) {
        luz += 0.2126 * pixels[i] + 0.7152 * pixels[i + 1] + 0.0722 * pixels[i + 2];
      }
      rodada.quadros.push({
        chegada: performance.timeOrigin + meta.receiveTime,
        apresentacao: performance.timeOrigin + meta.expectedDisplayTime,
        luz: luz / (pixels.length / 4),
      });
    };
    video.requestVideoFrameCallback(quadro);

    const aviso = new MutationObserver(() => {
      if (textoPerda !== null && document.body?.textContent.includes(textoPerda)) {
        evento("aviso-fonte-perdida");
        aviso.disconnect();
      }
    });
    if (textoPerda === null || !document.body.textContent.includes(textoPerda)) {
      aviso.observe(document.body, { childList: true, subtree: true, characterData: true });
    }

    const leitura = setInterval(async () => {
      if (conexao.connectionState === "closed") {
        // O sistema fechou a conexão. Espera um pouco pelo aviso na tela e termina a rodada.
        clearInterval(leitura);
        evento("conexao-fechada-pelo-sistema");
        setTimeout(() => {
          aviso.disconnect();
          video.srcObject = null;
          video.remove();
          rodada.encerrada = true;
        }, 2_000);
        return;
      }
      const relatorio = await conexao.getStats().catch(() => null);
      if (relatorio === null) {
        return;
      }
      const itens = [...relatorio.values()];
      const rtp = itens.find((i) => i.type === "inbound-rtp" && i.kind === "video");
      const transporte = itens.find((i) => i.type === "transport");
      const par = relatorio.get(transporte?.selectedCandidatePairId);
      if (rtp !== undefined) {
        rodada.estatisticas.push({
          t: agora(),
          largura: rtp.frameWidth ?? null,
          altura: rtp.frameHeight ?? null,
          recebidos: rtp.framesReceived ?? null,
          decodificados: rtp.framesDecoded ?? null,
          descartados: rtp.framesDropped ?? null,
          pacotesRecebidos: rtp.packetsReceived ?? null,
          pacotesPerdidos: rtp.packetsLost ?? null,
          travamentos: rtp.freezeCount ?? null,
          travadoS: rtp.totalFreezesDuration ?? null,
          bufferMedioMs:
            rtp.jitterBufferEmittedCount > 0
              ? Math.round((rtp.jitterBufferDelay / rtp.jitterBufferEmittedCount) * 10_000) / 10
              : null,
          ice: par === undefined ? null : (relatorio.get(par.localCandidateId)?.protocol ?? null),
        });
      }
    }, 1_000);
  }
}

/** Tira da página o que foi colhido desde a última leitura. */
function drenar() {
  return (window.__medicao?.rodadas ?? []).map((r) => ({
    inicio: r.inicio,
    encerrada: r.encerrada,
    quadros: r.quadros.splice(0),
    estatisticas: r.estatisticas.splice(0),
    eventos: r.eventos.splice(0),
  }));
}

/** A tela de teste: alterna entre claro e escuro a cada 2 a 3 s e guarda o instante de cada troca. */
function alternar() {
  window.__trocas = [];
  let claro = false;
  const trocar = () => {
    requestAnimationFrame(() => {
      claro = !claro;
      document.body.style.background = claro ? "#fff" : "#000";
      // O quadro seguinte da tela é a melhor estimativa de quando a troca apareceu.
      requestAnimationFrame((t) => window.__trocas.push({ t: performance.timeOrigin + t, claro }));
    });
    setTimeout(trocar, 2_000 + Math.random() * 1_000);
  };
  trocar();
}

// --- Coleta -------------------------------------------------------------------------------------------------------

export async function instrumentar(contexto, textoPerda) {
  await contexto.addInitScript(observar, textoPerda);
}

/** Junta as leituras das páginas. `paginas()` devolve as páginas do sistema ainda abertas. */
export function criarColeta(aoEncerrar) {
  const rodadas = new Map();
  return {
    rodadas,
    async ler(paginas) {
      for (const [i, pagina] of paginas.entries()) {
        const lidas = await pagina.evaluate(drenar).catch(() => []);
        for (const lida of lidas) {
          const chave = `${i}-${lida.inicio}`;
          const rodada = rodadas.get(chave) ?? {
            ...lida,
            quadros: [],
            estatisticas: [],
            eventos: [],
            encerrada: false,
          };
          rodadas.set(chave, rodada);
          rodada.numero ??= rodadas.size;
          rodada.quadros.push(...lida.quadros);
          rodada.estatisticas.push(...lida.estatisticas);
          rodada.eventos.push(...lida.eventos);
          if (lida.encerrada && !rodada.encerrada) {
            rodada.encerrada = true;
            aoEncerrar?.(rodada);
          }
        }
      }
    },
  };
}

const ARGUMENTOS = [
  // Uma janela atrás da outra não pode ter os quadros reduzidos pelo navegador.
  "--disable-features=CalculateNativeWinOcclusion",
  "--disable-backgrounding-occluded-windows",
  "--disable-renderer-backgrounding",
  "--disable-background-timer-throttling",
];

const abrirChrome = (headless) => chromium.launch({ channel: "chrome", headless, args: ARGUMENTOS });

async function medir({ url, saida }) {
  const locale = new URL("../../apps/frontend/src/locales/pt-BR/sistema.json", import.meta.url);
  const textoPerda = JSON.parse(readFileSync(locale, "utf8")).ao_vivo.rtsp.perdida;
  mkdirSync(saida, { recursive: true });
  const partida = new Date().toISOString().replaceAll(/[:.]/g, "-");
  const navegador = await abrirChrome(false);

  const tela = await (await navegador.newContext({ viewport: null })).newPage();
  await tela.setContent(
    "<title>Tela de teste: aponte o celular para cá</title><style>html,body{margin:0;height:100%;background:#000}</style>",
  );
  await tela.evaluate(alternar);

  const contexto = await navegador.newContext({ viewport: null });
  await instrumentar(contexto, textoPerda);
  const sistema = await contexto.newPage();
  await sistema.goto(url);

  const trocas = [];
  const gravar = (rodada) => {
    const nome = join(saida, `medicao-${partida}-rodada-${rodada.numero}.json`);
    writeFileSync(nome, `${JSON.stringify(calcular(rodada, trocas), null, 2)}\n`);
    return nome;
  };
  const coleta = criarColeta((rodada) => console.log(`Rodada ${rodada.numero} encerrada: ${gravar(rodada)}`));

  console.log("Medição aberta. Aponte o celular para a tela de teste e comece a luta ao vivo na janela do sistema.");
  console.log("Feche a janela do sistema para terminar.");
  let voltas = 0;
  let avisadas = 0;
  while (!sistema.isClosed() && navegador.isConnected()) {
    await new Promise((fim) => setTimeout(fim, 1_000));
    trocas.push(...(await tela.evaluate(() => window.__trocas.splice(0)).catch(() => [])));
    await coleta.ler(contexto.pages());
    for (; avisadas < coleta.rodadas.size; avisadas++) {
      console.log(`Rodada ${avisadas + 1} começou.`);
    }
    if (++voltas % 10 === 0) {
      for (const rodada of coleta.rodadas.values()) {
        if (!rodada.encerrada) {
          gravar(rodada);
        }
      }
    }
  }
  for (const rodada of coleta.rodadas.values()) {
    if (!rodada.encerrada) {
      console.log(`Rodada ${rodada.numero}, até a janela fechar: ${gravar(rodada)}`);
    }
  }
  await navegador.close().catch(() => undefined);
}

// --- Autoteste ----------------------------------------------------------------------------------------------------

/** Um vídeo local por WebRTC que repete a tela de teste com um atraso acrescentado. */
async function emitir(atrasoMs) {
  const canvas = document.createElement("canvas");
  canvas.width = 320;
  canvas.height = 180;
  const contexto = canvas.getContext("2d");
  setInterval(() => {
    const limite = performance.timeOrigin + performance.now() - atrasoMs;
    const vista = window.__historico.filter((t) => t.t <= limite).at(-1);
    contexto.fillStyle = vista?.claro ? "#ddd" : "#222";
    contexto.fillRect(0, 0, 320, 180);
  }, 10);
  const origem = new RTCPeerConnection();
  const destino = new RTCPeerConnection();
  origem.onicecandidate = (e) => destino.addIceCandidate(e.candidate);
  destino.onicecandidate = (e) => origem.addIceCandidate(e.candidate);
  origem.addTrack(canvas.captureStream(30).getVideoTracks()[0]);
  await origem.setLocalDescription(await origem.createOffer());
  await destino.setRemoteDescription(origem.localDescription);
  await destino.setLocalDescription(await destino.createAnswer());
  await origem.setRemoteDescription(destino.localDescription);
  // Como numa queda: a fonte para antes, e o sistema fecha a conexão depois.
  window.__encerrar = async () => {
    origem.close();
    await new Promise((fim) => setTimeout(fim, 2_000));
    destino.close();
  };
}

async function autoteste() {
  const navegador = await abrirChrome(true);
  let medidas;
  const medirAtraso = async (atrasoMs) => {
    const contexto = await navegador.newContext();
    await instrumentar(contexto, null);
    await contexto.route("**/*", (rota) =>
      rota.fulfill({ contentType: "text/html", body: "<!doctype html><body></body>" }),
    );
    const pagina = await contexto.newPage();
    await pagina.goto("http://localhost/autoteste");
    await pagina.evaluate(alternar);
    await pagina.evaluate(() => {
      window.__historico = window.__trocas;
    });
    await pagina.evaluate(emitir, atrasoMs);
    const coleta = criarColeta();
    await new Promise((fim) => setTimeout(fim, 25_000));
    await pagina.evaluate(() => window.__encerrar());
    await new Promise((fim) => setTimeout(fim, 1_000));
    await coleta.ler([pagina]);
    const trocas = await pagina.evaluate(() => window.__trocas);
    const [rodada] = coleta.rodadas.values();
    const resultado = calcular(rodada, trocas);
    console.log(`Atraso acrescentado: ${atrasoMs} ms. Medido:`, JSON.stringify(resultado.atrasoMs));
    console.log(`  Quadros: ${JSON.stringify(resultado.quadros)}`);
    await contexto.close();
    return resultado;
  };
  try {
    medidas = await Promise.all([0, 300].map(medirAtraso));
  } finally {
    await navegador.close();
  }
  const [base, atrasada] = medidas.map((m) => m.atrasoMs.chegada);
  const pausa = Math.max(...medidas.map((m) => m.intervalosMs.maximo));
  const semQuadroFalso = pausa < 1_500;
  console.log(`Maior intervalo entre quadros: ${pausa} ms (com o quadro vazio do fechamento, passaria de 2000).`);
  if (base.n < 5 || atrasada.n < 5) {
    console.log("Autoteste: FALHOU (menos de 5 trocas medidas).");
    return 1;
  }
  const diferenca = atrasada.p50 - base.p50;
  const passou = semQuadroFalso && Math.abs(diferenca - 300) <= 35;
  console.log(`Diferença entre as medianas: ${arredondar(diferenca)} ms (esperado: 300 ± 35).`);
  console.log(passou ? "Autoteste: passou." : "Autoteste: FALHOU.");
  return passou ? 0 : 1;
}

if (process.argv[1] !== undefined && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { values } = parseArgs({
    options: {
      url: { type: "string", default: "http://localhost:5173" },
      saida: { type: "string", default: join(tmpdir(), "senpai-medicao-celular") },
      autoteste: { type: "boolean", default: false },
    },
  });
  if (values.autoteste) {
    process.exitCode = await autoteste();
  } else {
    await medir({ url: values.url, saida: resolve(values.saida) });
  }
}
