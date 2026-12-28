/**
 * E2E da F07-05 (#147).
 *
 * F07-05a (decisões DD2, DD4 e DD5): o motor abre o modelo real no navegador, pelo servidor de desenvolvimento, com o
 * SHA-256 conferido e a página isolada entre origens; a tela mostra o modo (WebGPU ou CPU) e, na CPU, o motivo.
 *
 * F07-05b (decisões DD6 a DD12): a mesma conta vira administradora, cria o dojo como gestora e se convida como
 * kendoca; sem o consentimento de serviço, a análise é barrada; com ele, um vídeo sintético (canvas e MediaRecorder,
 * gerado na página, sem arquivo versionado) é processado quadro a quadro pelo modelo real, os keypoints vão para a
 * API e a tarefa é acompanhada até o fim. O vídeo não tem ninguém: a análise pode concluir com dados insuficientes ou
 * falhar com o código da tarefa; o teste aceita os dois e registra qual foi.
 *
 * F08-05b (#221; decisão E1): os dois ângulos da luta com o vídeo enviado recebem pela API os pontos de uma luta
 * sintética (a cena dos testes do ai-engine, gerada por `e2e/luta_sintetica.py`) e são analisados; a fusão é pedida e
 * lida pela tela. Sem SENPAI_E2E_PYTHON, essa parte é pulada.
 *
 * F08-06b (#225; decisão V10): a luta ao vivo com a câmera falsa do Chromium (`--use-fake-device-for-media-stream`,
 * pedindo duas câmeras; se o navegador der uma só, o teste segue com ela). As câmeras transmitem pelo WebSocket,
 * gravam o vídeo e, ao parar, cada uma vira uma pose guardada com a análise pedida. A imagem falsa não tem pessoa: a
 * análise pode concluir ou falhar; o teste aceita os dois e registra qual foi. Fica neste arquivo, e não num próprio,
 * para usar a mesma conta (o limite de cadastros por IP); por isso as opções da câmera falsa valem para o arquivo todo.
 *
 * F08-08c (#237; decisão W10): a luta ao vivo com o celular falso como a única câmera, pelo gateway (WHEP), com a
 * recusa de um endereço fora da rede. Só com SENPAI_E2E_RTSP_ARQUIVO (tools/dev/celular-falso.sh); no CI, é pulado.
 * Fica neste arquivo pelo mesmo motivo da luta ao vivo: a mesma conta e o mesmo dojo.
 *
 * Uma conta demo só, para não passar do limite de cadastros por IP. Sem o `.onnx` local (decisão D3 da F04), tudo é
 * pulado sem criar conta; sem SENPAI_E2E_PYTHON e SENPAI_DATABASE_URL, só a parte da análise é pulada.
 */
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { expect, test, type Browser, type Page } from "@playwright/test";

import { semAdministrador, tornarAdministrador } from "./administrador.mjs";
import { criarConta, criarDojoComoGestor, novaConta, primeiroAcesso, SISTEMA, sufixo } from "./demo";
import { emailsAtuais, pastaDosEmails, tokenDoEmail } from "./emails.mjs";

const conta = novaConta("motor", "Demo F07 Motor");
const nomeDojo = `Dojo Demo F07 Analise ${sufixo}`;
let pagina: Page;
let dojoId = "";
let comModelo = false;
let pesosDoModelo = "";
/** O resultado da luta com o vídeo enviado, cuja sessão ganha o segundo ângulo (F08-05b). */
let resultadoComAngulos = "";

test.describe.configure({ mode: "serial" });
test.setTimeout(180_000);
// Câmera falsa do Chromium, com a permissão já concedida (F08-06b). Não muda nada nos outros testes deste arquivo.
test.use({
  launchOptions: {
    args: ["--use-fake-device-for-media-stream=device-count=2", "--use-fake-ui-for-media-stream"],
  },
});

test.beforeAll(async ({ browser }: { browser: Browser }) => {
  const config = (await (await fetch(`${SISTEMA}/config.json`)).json()) as Record<string, unknown>;
  comModelo = "modelo" in config;
  if (!comModelo) {
    return;
  }
  pesosDoModelo = String((config.modelo as Record<string, unknown>).sha256);
  await criarConta(conta);
  if (semAdministrador() === null) {
    await tornarAdministrador(conta.email);
  }
  pagina = await (await browser.newContext({ locale: "pt-BR", baseURL: SISTEMA })).newPage();
});

test.beforeEach(() => {
  test.skip(!comModelo, "sem o modelo local em models/pose/yolo26 (decisão D3)");
});

const MODO = /^(WebGPU \(placa de vídeo\)|CPU \(WebAssembly\), mais lento)$/;

async function prepararMotor(page: Page): Promise<string> {
  await page.getByRole("button", { name: "Preparar o motor" }).click();
  const modo = page.getByRole("status").filter({ hasText: MODO });
  await expect(modo).toBeVisible({ timeout: 90_000 });
  return (await modo.textContent()) ?? "";
}

/** Vídeo WebM de 2 s, com um retângulo que se move, gravado na própria página. Não tem pessoa nenhuma. */
async function videoSintetico(page: Page): Promise<Buffer> {
  const bytes = await page.evaluate(async () => {
    const canvas = document.createElement("canvas");
    canvas.width = 320;
    canvas.height = 240;
    const contexto = canvas.getContext("2d");
    if (contexto === null) {
      throw new Error("sem canvas 2d");
    }
    const gravador = new MediaRecorder(canvas.captureStream(15), { mimeType: "video/webm" });
    const partes: Blob[] = [];
    gravador.ondataavailable = (evento) => {
      if (evento.data.size > 0) {
        partes.push(evento.data);
      }
    };
    const parou = new Promise<void>((fim) => {
      gravador.onstop = () => {
        fim();
      };
    });
    gravador.start(100);
    const inicio = performance.now();
    await new Promise<void>((fim) => {
      const desenhar = () => {
        const decorrido = performance.now() - inicio;
        contexto.fillStyle = "#203040";
        contexto.fillRect(0, 0, 320, 240);
        contexto.fillStyle = "#e0c070";
        contexto.fillRect(20 + (decorrido / 2000) * 240, 90, 40, 60);
        if (decorrido < 2000) {
          requestAnimationFrame(desenhar);
        } else {
          fim();
        }
      };
      desenhar();
    });
    gravador.stop();
    await parou;
    return Array.from(new Uint8Array(await new Blob(partes).arrayBuffer()));
  });
  return Buffer.from(bytes);
}

async function escolherVideo(page: Page) {
  const video = await videoSintetico(page);
  await page.getByLabel("Vídeo (MP4 ou WebM)").setInputFiles({
    name: "sintetico.webm",
    mimeType: "video/webm",
    buffer: video,
  });
}

/** Espera o fim da análise: o resumo, ou a falha da tarefa com o código (e não uma falha do envio). */
async function esperarFim(page: Page, rotulo: string) {
  const concluida = page.getByRole("heading", { name: "Análise concluída" });
  const falhou = page.getByRole("alert").filter({ hasText: "Detalhe técnico:" });
  await expect(concluida.or(falhou)).toBeVisible({ timeout: 120_000 });
  const desfecho = (await concluida.isVisible())
    ? "concluída"
    : ((await falhou.textContent()) ?? "").replace(/\s+/g, " ");
  test.info().annotations.push({ type: rotulo, description: desfecho });
}

/** Resultado da luta concluída (F07-06b): abre pelo botão do fim e confere a contagem, a nota e o player. */
async function abrirResultado(page: Page, dojo: string) {
  await expect(page.getByRole("heading", { name: "Análise concluída" })).toBeVisible();
  await page.getByRole("link", { name: "Ver o resultado" }).click();
  await expect(page).toHaveURL(new RegExp(`/dojo/${dojo}/analises/[0-9a-f-]{36}$`));
  await expect(page.getByRole("heading", { name: "Resultado da luta" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Golpes por lado e veredito" })).toBeVisible();
  await expect(page.getByText(/não uma decisão de arbitragem/)).toBeVisible();
  // Os keypoints vêm pela URL temporária: o player mostra o primeiro quadro e passa ao seguinte.
  await expect(page.getByText(/quadro 1 de \d+/)).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Quadro seguinte", exact: true }).click();
  await expect(page.getByText(/quadro 2 de \d+/)).toBeVisible();
}

test("o motor abre o modelo real e mostra o modo e o motivo", async () => {
  await pagina.goto("/entrar");
  await primeiroAcesso(pagina, conta);
  await expect(pagina.getByRole("heading", { name: `Olá, ${conta.nome}` })).toBeVisible();

  // Sem o papel de administrador, a tela do motor não abre (#281; ME5).
  test.skip(semAdministrador() !== null, semAdministrador() ?? "");
  await pagina.getByRole("button", { name: "Treinamento do Modelo" }).click();
  await pagina.getByRole("link", { name: "Motor de análise" }).click();
  await expect(pagina).toHaveURL("/motor");
  expect(await pagina.evaluate(() => crossOriginIsolated)).toBe(true);
  const texto = await prepararMotor(pagina);
  test.info().annotations.push({ type: "modo", description: texto });
  if (texto.startsWith("CPU")) {
    await expect(pagina.getByText("Por que a CPU")).toBeVisible();
  }
  await expect(pagina.getByRole("alert")).toHaveCount(0);

  await pagina.getByRole("button", { name: "Encerrar o motor" }).click();
  await expect(pagina.getByRole("button", { name: "Preparar o motor" })).toBeVisible();
});

test.describe("análise de um vídeo", () => {
  test.beforeEach(() => {
    test.skip(semAdministrador() !== null, semAdministrador() ?? "");
  });

  test("sem o consentimento de serviço, a análise é barrada", async () => {
    dojoId = await criarDojoComoGestor(pagina, nomeDojo, conta.email);
    const pasta = pastaDosEmails();
    const antes = await emailsAtuais(pasta);
    await pagina.goto(`/dojo/${dojoId}/convites`);
    await pagina.getByLabel("E-mail").fill(conta.email);
    await pagina.getByLabel("Perfil", { exact: true }).selectOption("kendoca");
    await pagina.getByRole("button", { name: "Enviar o convite" }).click();
    await expect(pagina.getByText(`Convite enviado para ${conta.email}.`)).toBeVisible();
    const token = await tokenDoEmail(pasta, conta.email, antes, "/convite");
    await pagina.goto(`/convite?token=${token}`);
    await pagina.getByRole("button", { name: "Aceitar o convite" }).click();
    await expect(pagina).toHaveURL("/conta/consentimentos");

    await pagina.goto(`/dojo/${dojoId}`);
    await pagina.getByRole("link", { name: "Nova luta" }).click();
    await expect(pagina).toHaveURL(`/dojo/${dojoId}/lutas/nova`);
    await expect(pagina.getByText(/Falta o seu consentimento de serviço/)).toBeVisible();
    await pagina.getByRole("link", { name: "Ir para os consentimentos" }).click();
    const painel = pagina.getByRole("region", { name: nomeDojo });
    await painel.getByRole("button", { name: "Conceder" }).first().click();
    await expect(painel.getByText(/Concedido em/)).toBeVisible();
  });

  test("luta: processa o vídeo no navegador, cancela, processa de novo, envia e acompanha", async () => {
    await pagina.goto(`/dojo/${dojoId}/lutas/nova`);
    test.info().annotations.push({ type: "modo", description: await prepararMotor(pagina) });
    await escolherVideo(pagina);

    await pagina.getByRole("button", { name: "Processar o vídeo" }).click();
    await pagina.getByRole("button", { name: "Cancelar o processamento" }).click();
    await expect(pagina.getByRole("button", { name: "Processar o vídeo" })).toBeVisible();

    await escolherVideo(pagina);
    await pagina.getByRole("button", { name: "Processar o vídeo" }).click();
    await expect(pagina.getByRole("button", { name: "Enviar e analisar" })).toBeVisible({ timeout: 120_000 });
    const resumo = pagina.getByText(/quadros analisados/);
    test.info().annotations.push({ type: "processamento", description: (await resumo.textContent()) ?? "" });
    await expect(pagina.getByText(/quadros por segundo, medidos no vídeo/)).toBeVisible();
    await expect(pagina.getByRole("checkbox", { name: "Enviar também o vídeo" })).not.toBeChecked();

    await pagina.getByRole("button", { name: "Enviar e analisar" }).click();
    await esperarFim(pagina, "luta");

    // Resultado (F07-06b): sem vídeo enviado, só o esqueleto; depois a lista das análises.
    await abrirResultado(pagina, dojoId);
    await expect(pagina.getByRole("radio", { name: "Só o esqueleto" })).toBeChecked();
    await expect(pagina.getByRole("radio", { name: "Vídeo enviado" })).toBeDisabled();

    // Correção de Aka e Shiro (F07-06c): análise nova na fila, com a original preservada.
    const original = pagina.url();
    const correcao = pagina.getByRole("region", { name: "Aka e Shiro trocados?" });
    await correcao.getByRole("button", { name: "Corrigir Aka e Shiro" }).click();
    await correcao.getByRole("dialog").getByRole("button", { name: "Corrigir Aka e Shiro" }).click();
    await correcao.getByRole("link", { name: "Ver a análise corrigida" }).click({ timeout: 120_000 });
    await expect(pagina.getByText(/Aka e Shiro trocados em relação à análise original/)).toBeVisible();
    await pagina.getByRole("link", { name: "Ver a análise original" }).click();
    await expect(pagina).toHaveURL(original);

    await pagina.getByRole("link", { name: "Voltar para as análises" }).click();
    await expect(pagina.getByRole("heading", { name: "Análises" })).toBeVisible();
    await expect(pagina.getByRole("link", { name: /^Luta de/ }).first()).toBeVisible();
  });

  test("luta com o vídeo enviado: o player abre o vídeo pela URL temporária", async () => {
    await pagina.goto(`/dojo/${dojoId}/lutas/nova`);
    await prepararMotor(pagina);
    await escolherVideo(pagina);
    await pagina.getByRole("button", { name: "Processar o vídeo" }).click();
    await expect(pagina.getByRole("button", { name: "Enviar e analisar" })).toBeVisible({ timeout: 120_000 });
    await pagina.getByRole("checkbox", { name: "Enviar também o vídeo" }).check();
    await pagina.getByRole("checkbox", { name: /^Li e aceito a declaração/ }).check();
    await pagina.getByRole("button", { name: "Enviar e analisar" }).click();
    await esperarFim(pagina, "luta com vídeo");

    await abrirResultado(pagina, dojoId);
    resultadoComAngulos = pagina.url();
    await expect(pagina.getByRole("radio", { name: "Vídeo enviado" })).toBeChecked();
    const video = pagina.getByLabel("Vídeo analisado");
    await expect(video).toHaveAttribute("src", /^\/api\/v1\/objetos\//);
    await expect.poll(() => video.evaluate((elemento: HTMLVideoElement) => elemento.readyState)).toBeGreaterThan(0);

    // Outro ângulo (F07-06c): medido no navegador e enviado para a mesma sessão; a grade mostra os dois.
    const grade = pagina.getByRole("region", { name: "Vídeos da sessão" });
    await expect(grade.getByLabel("Ângulo 1")).toBeVisible();
    const angulo = grade.getByRole("group", { name: "Adicionar outro ângulo à sessão" });
    await angulo.getByLabel("Vídeo (MP4 ou WebM)").setInputFiles({
      name: "angulo.webm",
      mimeType: "video/webm",
      buffer: await videoSintetico(pagina),
    });
    await angulo.getByRole("checkbox", { name: /^Li e aceito a declaração/ }).check();
    await angulo.getByRole("button", { name: "Medir e enviar o vídeo" }).click();
    await expect(angulo.getByText("Vídeo enviado para a sessão.")).toBeVisible({ timeout: 60_000 });
    await expect(grade.getByLabel("Ângulo 2")).toBeVisible();
  });

  test("treino: envia também o vídeo, com a declaração, e acompanha", async () => {
    await pagina.goto(`/dojo/${dojoId}/treinos/novo`);
    await prepararMotor(pagina);
    await escolherVideo(pagina);
    await pagina.getByRole("button", { name: "Processar o vídeo" }).click();
    await expect(pagina.getByRole("button", { name: "Enviar e analisar" })).toBeVisible({ timeout: 120_000 });

    await pagina.getByRole("checkbox", { name: "Enviar também o vídeo" }).check();
    const enviar = pagina.getByRole("button", { name: "Enviar e analisar" });
    await expect(enviar).toBeDisabled();
    await pagina.getByRole("checkbox", { name: /^Li e aceito a declaração/ }).check();
    await enviar.click();
    await esperarFim(pagina, "treino");
  });

  test("histórico com filtros e exportação do resultado (F07-07b)", async () => {
    await pagina.goto(`/dojo/${dojoId}/analises`);
    const lutas = pagina.getByRole("link", { name: /^Luta de/ });
    // Duas lutas e a correção da primeira (o treino sem ninguém em cena não gera análise).
    await expect(lutas).toHaveCount(3);

    await pagina.getByLabel("Tipo").selectOption("treino");
    await expect(pagina).toHaveURL(/[?&]tipo=treino/);
    await expect(
      pagina.getByRole("link", { name: /^Treino de/ }).or(pagina.getByText("Nenhuma análise com esses filtros.")),
    ).toBeVisible();
    await expect(lutas).toHaveCount(0);
    await pagina.getByLabel("Tipo").selectOption("luta");
    await expect(lutas).toHaveCount(3);

    const hoje = new Date();
    const dia = (d: Date) =>
      `${String(d.getFullYear())}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    const ontem = new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate() - 1);
    await pagina.getByLabel("De", { exact: true }).fill(dia(hoje));
    await expect(lutas).toHaveCount(3);
    await pagina.getByLabel("Até").fill(dia(ontem));
    await expect(pagina.getByRole("alert")).toHaveText("A data inicial é depois da data final.");
    await pagina.getByLabel("De", { exact: true }).fill(dia(ontem));
    await expect(pagina.getByText("Nenhuma análise com esses filtros.")).toBeVisible();
    await pagina.getByRole("button", { name: "Limpar os filtros" }).click();
    await expect(pagina).toHaveURL(new RegExp(`/dojo/${dojoId}/analises$`));
    await expect(lutas).toHaveCount(3);

    // Exportação no navegador: o download acontece, e o conteúdo é lido do Blob que a página gerou.
    await lutas.first().click();
    await expect(pagina.getByRole("heading", { name: "Resultado da luta" })).toBeVisible();
    await pagina.evaluate(() => {
      const janela = window as unknown as { blobsExportados: Blob[] };
      janela.blobsExportados = [];
      const original = URL.createObjectURL.bind(URL);
      URL.createObjectURL = (objeto: Blob | MediaSource) => {
        if (objeto instanceof Blob) {
          janela.blobsExportados.push(objeto);
        }
        return original(objeto);
      };
    });
    const [json] = await Promise.all([
      pagina.waitForEvent("download"),
      pagina.getByRole("button", { name: "Exportar em JSON" }).click(),
    ]);
    expect(json.suggestedFilename()).toMatch(/^senpai-luta-\d{4}-\d{2}-\d{2}-[0-9a-f]{8}\.json$/);
    const [md] = await Promise.all([
      pagina.waitForEvent("download"),
      pagina.getByRole("button", { name: "Exportar em Markdown" }).click(),
    ]);
    expect(md.suggestedFilename()).toMatch(/^senpai-luta-.+\.md$/);
    const [textoJson, textoMd] = await pagina.evaluate(() =>
      Promise.all((window as unknown as { blobsExportados: Blob[] }).blobsExportados.map((blob) => blob.text())),
    );
    const exportado = JSON.parse(textoJson) as { id: string; documento: { schema_version: string } };
    expect(pagina.url()).toContain(exportado.id);
    expect(exportado.documento.schema_version).toBe("match-analysis.v1");
    expect(textoMd).toContain("# Resultado da luta");
    expect(textoMd).toContain("| Aka |");
    expect(textoMd).toContain("não uma decisão de arbitragem");
  });

  test("painel com os dados reais (F07-07c)", async () => {
    await pagina.goto(`/dojo/${dojoId}/desempenho`);
    await expect(pagina.getByRole("heading", { name: "Desempenho" })).toBeVisible();
    // A original substituída pela correção de Aka e Shiro não conta (#194): duas lutas.
    await expect(pagina.getByText("Lutas analisadas").locator("xpath=following-sibling::dd")).toHaveText("2");
    const lutas = pagina.getByRole("region", { name: "Golpes por luta, por veredito" });
    // Sem o lado informado nas lutas, o painel soma os dois lados (#194).
    await expect(lutas.getByText(/nenhuma luta do período tem o lado do kendoca informado/)).toBeVisible();
    await expect(lutas.getByRole("img", { name: "Golpes por luta, por veredito" })).toBeVisible();
    await lutas.getByText("Ver os dados em tabela").click();
    await expect(lutas.getByRole("table").getByRole("row")).toHaveCount(3);
    // O treino sintético não tem ninguém em cena e não gera análise.
    await expect(pagina.getByText("Nenhum treino com um só praticante no período.")).toBeVisible();
  });

  test("análise fundida dos ângulos: pedida na grade, lida na tela, no histórico e no painel (F08-05b)", async () => {
    const python = process.env.SENPAI_E2E_PYTHON;
    test.skip(!python, "defina SENPAI_E2E_PYTHON (o Python do .venv-baseline) para gerar a luta sintética");
    test.skip(resultadoComAngulos === "", "a luta com o vídeo enviado não chegou ao resultado");
    const antes = await lutasNoPainel(pagina, dojoId);
    const analise = resultadoComAngulos.split("/").at(-1) ?? "";
    expect(await analisarAngulosPelaApi(pagina, dojoId, analise, python ?? "")).toBe(2);

    await pagina.goto(resultadoComAngulos);
    const grade = pagina.getByRole("region", { name: "Vídeos da sessão" });
    await expect(grade.getByText(/conta no painel pela análise fundida/)).toBeVisible();
    await grade.getByRole("button", { name: "Analisar a luta com todos os ângulos" }).click();
    await grade.getByRole("link", { name: "Ver a análise fundida dos ângulos" }).click({ timeout: 120_000 });
    await expect(pagina.getByRole("heading", { name: "Resultado da luta com 2 ângulos" })).toBeVisible();
    await expect(pagina.getByRole("table", { name: "Golpes por lado e veredito" })).toBeVisible();
    await expect(pagina.getByRole("region", { name: "Ângulos usados" }).getByText("Ângulo 2")).toBeVisible();

    const golpes = pagina.getByRole("region", { name: "Golpes da luta" });
    const ver = golpes.getByRole("button", { name: /^Ver nos vídeos/ });
    const quantos = await ver.count();
    test.info().annotations.push({ type: "golpes fundidos", description: String(quantos) });
    if (quantos > 0) {
      await expect(golpes.getByText(/ângulos confirmaram; quórum \d/).first()).toBeVisible();
      const instante = pagina.getByRole("region", { name: "Vídeos da sessão" }).getByText(/ s de \d+,\d{2} s$/);
      await expect(instante).toBeVisible();
      const inicial = await instante.textContent();
      await ver.first().click();
      await expect(instante).not.toHaveText(inicial ?? "");
    } else {
      await expect(golpes.getByText("Nenhum golpe foi encontrado nos ângulos.")).toBeVisible();
    }
    await expect(
      pagina.getByRole("region", { name: "Vídeos da sessão" }).getByText("Esta é a análise fundida vigente."),
    ).toBeVisible();

    // Histórico: a fundida aparece como luta; no painel, a luta de vários ângulos continua contando uma vez (R4).
    await pagina.goto(`/dojo/${dojoId}/analises`);
    await expect(pagina.getByRole("link", { name: /^Luta com 2 ângulos de/ })).toBeVisible();
    expect(await lutasNoPainel(pagina, dojoId)).toBe(antes);
  });

  test("luta ao vivo com a câmera falsa: transmite, grava, para e pede a análise de cada câmera (F08-06b)", async () => {
    test.setTimeout(300_000);
    await pagina.goto(`/dojo/${dojoId}`);
    await pagina.getByRole("link", { name: "Luta ao vivo" }).click();
    await expect(pagina).toHaveURL(`/dojo/${dojoId}/lutas/ao-vivo`);

    await pagina.getByRole("button", { name: "Procurar câmeras deste computador" }).click();
    const lista = pagina.getByRole("listitem").getByRole("checkbox");
    await expect(lista.first()).toBeVisible();
    const quantas = Math.min(await lista.count(), 2);
    test.info().annotations.push({ type: "câmeras falsas", description: String(await lista.count()) });
    for (let i = 0; i < quantas; i += 1) {
      await lista.nth(i).check();
    }
    await expect(pagina.getByLabel(/^Imagem da câmera/)).toHaveCount(quantas);

    test.info().annotations.push({ type: "modo", description: await prepararMotor(pagina) });
    const motores = pagina.getByText(/^\d+ motores para \d+ câmeras$/);
    test.info().annotations.push({ type: "motores", description: (await motores.textContent()) ?? "" });

    await pagina.getByRole("checkbox", { name: "Gravar o vídeo de cada câmera" }).check();
    const iniciar = pagina.getByRole("button", { name: "Começar a luta ao vivo" });
    await expect(iniciar).toBeDisabled();
    await pagina.getByRole("checkbox", { name: /^Li e aceito a declaração/ }).check();
    await iniciar.click();

    const cameras = pagina.getByRole("region", { name: /^Câmera \d/ });
    await expect(cameras).toHaveCount(quantas);
    for (let i = 0; i < quantas; i += 1) {
      await expect(cameras.nth(i).getByRole("status").first()).toHaveText("ao vivo", { timeout: 30_000 });
      // Pontos aceitos pelo servidor e a métrica do servidor (V8).
      await expect(cameras.nth(i).getByText(/^[1-9]\d* no servidor/)).toBeVisible({ timeout: 60_000 });
    }
    await expect(cameras.first().getByText(/^mediana \d+ ms/)).toBeVisible({ timeout: 30_000 });
    await pagina.waitForTimeout(5000);
    for (let i = 0; i < quantas; i += 1) {
      const dados = (await cameras.nth(i).locator("dl").textContent()) ?? "";
      test.info().annotations.push({ type: `câmera ${String(i + 1)}`, description: dados.replace(/\s+/g, " ") });
    }

    await pagina.getByRole("button", { name: "Parar" }).click();
    const resultado = pagina.getByRole("heading", { name: "Resultado da luta" });
    const nenhuma = pagina.getByRole("alert").filter({ hasText: "Nenhuma análise foi concluída." });
    await expect(resultado.or(nenhuma)).toBeVisible({ timeout: 240_000 });
    if (await resultado.isVisible()) {
      test.info().annotations.push({ type: "luta ao vivo", description: "concluída" });
      await expect(pagina).toHaveURL(new RegExp(`/dojo/${dojoId}/analises/[0-9a-f-]{36}$`));
      // O vídeo gravado de cada câmera está na grade da luta.
      const grade = pagina.getByRole("region", { name: "Vídeos da sessão" });
      await expect(grade.getByLabel(`Ângulo ${String(quantas)}`)).toBeVisible();
    } else {
      const motivos = await pagina
        .getByRole("region", { name: /^Câmera \d/ })
        .getByRole("alert")
        .allTextContents();
      test.info().annotations.push({ type: "luta ao vivo", description: motivos.join(" | ") });
    }
  });

  test("luta ao vivo com o celular falso pelo gateway: recusa o endereço fora da rede, transmite e para (F08-08c)", async () => {
    // Pré-requisitos (docs/SETUP.md, seção 18): tools/dev/celular-falso.sh e o gateway com a rede do Compose.
    const arquivo = process.env.SENPAI_E2E_RTSP_ARQUIVO;
    test.skip(!arquivo || !existsSync(arquivo), "defina SENPAI_E2E_RTSP_ARQUIVO (tools/dev/celular-falso.sh)");
    test.setTimeout(300_000);
    const endereco = readFileSync(arquivo ?? "", "utf8").trim();

    /** Abre a tela, cadastra a fonte RTSP como a única câmera e prepara o motor. */
    async function prepararComFonte(rtsp: string) {
      await pagina.goto(`/dojo/${dojoId}/lutas/ao-vivo`);
      // O endereço inteiro no campo do IP é separado nos campos; o segundo clique adiciona (F08-08e, #244).
      const ip = pagina.getByLabel("IP", { exact: true });
      await ip.fill(rtsp);
      await pagina.getByRole("button", { name: "Adicionar" }).click();
      await expect(ip).toHaveValue(/^[\d.]+$/);
      await pagina.getByRole("button", { name: "Adicionar" }).click();
      await expect(ip).toHaveValue("");
      const fonte = pagina.getByRole("region", { name: "Câmera 1: Celular ou câmera IP 1" });
      await expect(fonte.getByText("O vídeo aparece ao começar.")).toBeVisible();
      await expect(fonte.getByText(/sem criptografia pelo Wi-Fi/)).toBeVisible();
      await prepararMotor(pagina);
      return fonte;
    }

    // Um IP fora das redes do gateway: o backend recusa, sem repetir o endereço.
    await prepararComFonte("rtsp://teste:teste@10.255.255.1:8554/live");
    await pagina.getByRole("button", { name: "Começar a luta ao vivo" }).click();
    await expect(
      pagina.getByRole("alert").filter({ hasText: /^Celular ou câmera IP 1: Endereço RTSP recusado/ }),
    ).toBeVisible({
      timeout: 30_000,
    });
    expect(await pagina.content()).not.toContain("10.255.255.1");

    // A câmera sem usuário e senha, com parâmetros no caminho: a imagem chega, e a luta é cancelada.
    const aberta = `rtsp://${new URL(endereco).host}/aberta?channel=1&subtype=0`;
    const semSenha = await prepararComFonte(aberta);
    await pagina.getByRole("button", { name: "Começar a luta ao vivo" }).click();
    await expect(semSenha.getByRole("status").first()).toHaveText("ao vivo", { timeout: 60_000 });
    await expect(semSenha.getByText(/^[1-9]\d* no servidor/)).toBeVisible({ timeout: 60_000 });
    await pagina.getByRole("button", { name: "Cancelar", exact: true }).click();
    await pagina.getByRole("alertdialog").getByRole("button").first().click();
    await expect(pagina.getByText(/^A luta ao vivo foi cancelada/)).toBeVisible({ timeout: 30_000 });

    const fonte = await prepararComFonte(endereco);
    await pagina.getByRole("button", { name: "Começar a luta ao vivo" }).click();
    await expect(pagina.getByRole("region", { name: /^Câmera \d/ })).toHaveCount(1);
    await expect(fonte.getByLabel("Imagem da câmera Celular ou câmera IP 1")).toBeVisible({ timeout: 60_000 });
    await expect(fonte.getByRole("status").first()).toHaveText("ao vivo", { timeout: 30_000 });
    await expect(fonte.getByText(/^[1-9]\d* no servidor/)).toBeVisible({ timeout: 60_000 });
    expect(await pagina.content()).not.toContain(endereco);
    await pagina.waitForTimeout(5000);
    const dados = (await fonte.locator("dl").textContent()) ?? "";
    test.info().annotations.push({ type: "celular falso", description: dados.replace(/\s+/g, " ") });

    await pagina.getByRole("button", { name: "Parar" }).click();
    const resultado = pagina.getByRole("heading", { name: "Resultado da luta" });
    const nenhuma = pagina.getByRole("alert").filter({ hasText: "Nenhuma análise foi concluída." });
    await expect(resultado.or(nenhuma)).toBeVisible({ timeout: 240_000 });
    test.info().annotations.push({
      type: "luta ao vivo com o celular",
      description: (await resultado.isVisible()) ? "concluída" : "nenhuma análise concluída (imagem sem pessoa)",
    });
  });
});

/** Os pontos da luta sintética, nas dimensões do vídeo, com os pesos aprovados (decisão E1). */
function lutaSintetica(python: string, largura: number, altura: number): string {
  const script = fileURLToPath(new URL("./luta_sintetica.py", import.meta.url));
  return execFileSync(
    python,
    ["-I", script, "--pesos", pesosDoModelo, "--largura", String(largura), "--altura", String(altura)],
    { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 },
  );
}

/** Pede pela API, na própria página (mesmo cookie e mesma origem), a análise de cada ângulo com os pontos dados. */
async function analisarAngulosPelaApi(page: Page, dojo: string, analise: string, python: string): Promise<number> {
  const sessao = await page.evaluate(
    async ([d, a]) => {
      const lida = (await (await fetch(`/api/v1/dojos/${d}/analises/${a}`)).json()) as { sessao_id: string };
      const detalhe = (await (await fetch(`/api/v1/dojos/${d}/sessoes/${lida.sessao_id}`)).json()) as {
        id: string;
        videos: { id: string; situacao: string; largura: number; altura: number }[];
      };
      return { id: detalhe.id, videos: detalhe.videos.filter((v) => v.situacao === "disponivel") };
    },
    [dojo, analise] as const,
  );
  for (const video of sessao.videos) {
    const texto = lutaSintetica(python, video.largura, video.altura);
    const tarefa = await page.evaluate(
      async ([d, s, v, corpo]) => {
        const gzip = new Blob([corpo]).stream().pipeThrough(new CompressionStream("gzip"));
        const pose = await fetch(`/api/v1/dojos/${d}/sessoes/${s}/poses?video_id=${v}`, {
          method: "POST",
          headers: { "Content-Type": "application/x-ndjson", "Content-Encoding": "gzip" },
          body: await new Response(gzip).arrayBuffer(),
        });
        if (!pose.ok) {
          throw new Error(`poses: ${String(pose.status)} ${await pose.text()}`);
        }
        const { id } = (await pose.json()) as { id: string };
        const pedido = await fetch(`/api/v1/dojos/${d}/sessoes/${s}/analises`, {
          method: "POST",
          headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
          body: JSON.stringify({ pose_id: id, perfil: null, modalidade: null, trechos_ms: null }),
        });
        if (!pedido.ok) {
          throw new Error(`análise: ${String(pedido.status)} ${await pedido.text()}`);
        }
        return ((await pedido.json()) as { id: string }).id;
      },
      [dojo, sessao.id, video.id, texto] as const,
    );
    await expect
      .poll(
        () =>
          page.evaluate(
            async ([d, t]) =>
              ((await (await fetch(`/api/v1/dojos/${d}/tarefas/${t}`)).json()) as { situacao: string }).situacao,
            [dojo, tarefa] as const,
          ),
        { timeout: 120_000 },
      )
      .toBe("concluida");
  }
  return sessao.videos.length;
}

async function lutasNoPainel(page: Page, dojo: string): Promise<string> {
  await page.goto(`/dojo/${dojo}/desempenho`);
  const valor = page.getByText("Lutas analisadas").locator("xpath=following-sibling::dd");
  await expect(valor).toHaveText(/^\d+$/);
  return (await valor.textContent()) ?? "";
}
