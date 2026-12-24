/**
 * E2E da F07-04a (#141): o responsável abre o link do e-mail sem sessão (o token não vai para o endereço; decisão BB9),
 * faz o primeiro acesso com MFA e confirma; perfil e sessões; exportação com download; exclusão agendada e cancelada
 * pelo link do e-mail, com novo acesso depois; reinício do MFA na conta, com a nova configuração no acesso seguinte
 * (MFA-2, #164). Cria duas contas demo (o adulto e o menor).
 */
import { expect, test, type Browser, type Page } from "@playwright/test";

import { descreverFalha, emailsAtuais, pastaDosEmails, tokenDoEmail } from "./emails.mjs";
import { passo, totp } from "./totp";

const SISTEMA = "http://localhost:5173";

function aleatorio(bytes: number): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(bytes)), (b) => b.toString(16).padStart(2, "0")).join("");
}

const sufixo = `${Date.now().toString(36)}-${aleatorio(3)}`;
const adulto = {
  email: `demo-f07-e2e-resp-${sufixo}@example.invalid`,
  senha: aleatorio(18),
  nome: "Demo F07 Responsavel",
};
const menor = { email: `demo-f07-e2e-menor-${sufixo}@example.invalid`, senha: aleatorio(18), nome: "Demo F07 Menor" };
let tokenResponsavel = "";
let segredo = "";
let passoUsado = -1;
let pagina: Page;

test.describe.configure({ mode: "serial" });
test.setTimeout(120_000);

async function chamar(caminho: string, corpo: unknown, esperado: number) {
  const resposta = await fetch(`${SISTEMA}/api/v1${caminho}`, {
    method: "POST",
    headers: { "content-type": "application/json", origin: SISTEMA },
    body: JSON.stringify(corpo),
  });
  expect(resposta.status, await descreverFalha(resposta, caminho, esperado)).toBe(esperado);
}

async function codigoNovo(): Promise<string> {
  while (passo() === passoUsado) {
    await new Promise((fim) => setTimeout(fim, 1000));
  }
  passoUsado = passo();
  return totp(segredo, passoUsado);
}

/**
 * Preenche e envia o acesso, esperando a resposta do login. Um clique durante a troca de rota que leva a /entrar pode
 * não enviar o formulário (#235): sem resposta em 5 s, clica uma vez mais e registra a repetição.
 */
async function credenciais(page: Page) {
  await page.getByLabel("E-mail").fill(adulto.email);
  await page.getByLabel("Senha").fill(adulto.senha);
  const login = (tempo: number) =>
    page.waitForResponse(
      (resposta) => resposta.request().method() === "POST" && resposta.url().endsWith("/api/v1/auth/login"),
      { timeout: tempo },
    );
  const primeira = login(5_000);
  await page.getByRole("button", { name: "Entrar" }).click();
  if ((await primeira.catch(() => null)) === null) {
    console.warn("e2e/conta.spec.ts: o login não respondeu ao primeiro clique; clicando de novo (#235)");
    const segunda = login(10_000);
    await page.getByRole("button", { name: "Entrar" }).click();
    await segunda;
  }
}

test.beforeAll(async ({ browser }: { browser: Browser }) => {
  const pasta = pastaDosEmails();
  let antes = await emailsAtuais(pasta);
  await chamar("/auth/cadastro", { ...adulto, data_nascimento: "1985-03-03" }, 202);
  await chamar(
    "/auth/email/confirmar",
    { token: await tokenDoEmail(pasta, adulto.email, antes, "/confirmar-email") },
    200,
  );

  antes = await emailsAtuais(pasta);
  await chamar("/auth/cadastro", { ...menor, data_nascimento: "2014-05-05", responsavel_email: adulto.email }, 202);
  await chamar(
    "/auth/email/confirmar",
    { token: await tokenDoEmail(pasta, menor.email, antes, "/confirmar-email") },
    200,
  );
  tokenResponsavel = await tokenDoEmail(pasta, adulto.email, antes, "/responsavel/confirmar");

  pagina = await (await browser.newContext({ locale: "pt-BR", baseURL: SISTEMA })).newPage();
});

test("responsável: link sem sessão, primeiro acesso com MFA e confirmação", async () => {
  await pagina.goto(`/responsavel/confirmar?token=${tokenResponsavel}`);
  await expect(pagina).toHaveURL("/entrar?volta=%2Fconta%2Fresponsavel");
  expect(pagina.url()).not.toContain(tokenResponsavel);

  await credenciais(pagina);
  await expect(pagina.getByRole("heading", { name: "Configure a verificação em duas etapas" })).toBeVisible();
  segredo = ((await pagina.locator("code").textContent()) ?? "").replace(/\s/g, "");
  await pagina.getByLabel("Código").fill(await codigoNovo());
  await pagina.getByRole("button", { name: "Ativar" }).click();
  await pagina.getByRole("checkbox", { name: "Guardei os códigos num lugar seguro" }).check();
  await pagina.getByRole("button", { name: "Continuar" }).click();

  await expect(pagina).toHaveURL("/conta/responsavel");
  await pagina.getByRole("button", { name: "Confirmar" }).click();
  await expect(pagina.getByText(`Agora você é responsável por ${menor.nome}.`)).toBeVisible();
  await expect(pagina.getByRole("link", { name: "Menores" })).toBeVisible();
  await pagina.getByRole("link", { name: "Ver o menor" }).click();
  await expect(pagina.getByRole("heading", { name: menor.nome })).toBeVisible();
  await expect(pagina.getByText("O menor ainda não tem vínculo com um dojo.")).toBeVisible();
});

test("perfil: nome salvo, graduação só para leitura e sessões ativas", async () => {
  await pagina.goto("/conta");
  // A graduação é atribuída pelo gestor do dojo ou pelo administrador (#173, ADR 0014).
  await expect(pagina.getByText("Não informada")).toBeVisible();
  await expect(pagina.getByRole("textbox", { name: "Graduação" })).toHaveCount(0);
  // O nome é salvo de novo, sem espaços nas pontas; os testes seguintes contam com ele.
  await pagina.getByLabel("Nome").fill(`  ${adulto.nome}  `);
  await pagina.getByRole("button", { name: "Salvar" }).click();
  await expect(pagina.getByText("Perfil salvo.")).toBeVisible();
  await pagina.reload();
  await expect(pagina.getByLabel("Nome")).toHaveValue(adulto.nome);
  await expect(pagina.getByText("esta sessão")).toBeVisible();
});

test("exportação: pedida, pronta pelo trabalhador e baixada", async () => {
  await pagina.goto("/conta/dados");
  await pagina.getByRole("button", { name: "Pedir a exportação" }).click();
  await expect(async () => {
    await pagina.getByRole("button", { name: "Atualizar" }).click();
    await expect(pagina.getByText(/: pronta/)).toBeVisible({ timeout: 2000 });
  }).toPass({ timeout: 90_000 });
  await pagina.getByRole("button", { name: "Gerar o link de download" }).click();
  const baixando = pagina.waitForEvent("download");
  await pagina.getByRole("link", { name: /Baixar o arquivo/ }).click();
  const arquivo = await baixando;
  expect(await arquivo.failure()).toBeNull();
});

test("exclusão agendada e cancelada pelo link do e-mail; a conta volta a entrar", async () => {
  const pasta = pastaDosEmails();
  const antes = await emailsAtuais(pasta);
  await pagina.goto("/conta/dados");
  await pagina.getByLabel("Senha").fill(adulto.senha);
  await pagina.getByLabel("Código do aplicativo ou de recuperação").fill(await codigoNovo());
  await pagina.getByLabel(/Digite/).fill("excluir a conta");
  await pagina.getByRole("button", { name: "Agendar a exclusão" }).click();
  await expect(pagina).toHaveURL("/exclusao-agendada");
  await expect(pagina.getByText(/A conta será excluída em/)).toBeVisible();

  const token = await tokenDoEmail(pasta, adulto.email, antes, "/cancelar-exclusao");
  await pagina.goto(`/cancelar-exclusao?token=${token}`);
  await pagina.getByRole("button", { name: "Cancelar a exclusão" }).click();
  await expect(pagina.getByRole("status")).toContainText("Exclusão cancelada");

  await pagina.goto("/entrar");
  await credenciais(pagina);
  await pagina.getByLabel("Código").fill(await codigoNovo());
  await pagina.getByRole("button", { name: "Verificar" }).click();
  await expect(pagina.getByRole("heading", { name: `Olá, ${adulto.nome}` })).toBeVisible();
});

test("MFA reiniciado na conta: as sessões terminam e o próximo acesso configura de novo (#164)", async () => {
  await pagina.goto("/conta");
  const secao = pagina.getByRole("region", { name: "Reiniciar a verificação em duas etapas" });
  await secao.getByLabel("Senha").fill(adulto.senha);
  await secao.getByLabel("Código do aplicativo ou de recuperação").fill(await codigoNovo());
  await secao.getByRole("button", { name: "Reiniciar a verificação" }).click();
  await expect(pagina).toHaveURL("/entrar");
  await expect(pagina.getByRole("status")).toContainText("A verificação em duas etapas foi reiniciada");

  await credenciais(pagina);
  await expect(pagina.getByRole("heading", { name: "Configure a verificação em duas etapas" })).toBeVisible();
  const novo = ((await pagina.locator("code").textContent()) ?? "").replace(/\s/g, "");
  expect(novo).not.toBe(segredo);
  segredo = novo;
  await pagina.getByLabel("Código").fill(await codigoNovo());
  await pagina.getByRole("button", { name: "Ativar" }).click();
  await pagina.getByRole("checkbox", { name: "Guardei os códigos num lugar seguro" }).check();
  await pagina.getByRole("button", { name: "Continuar" }).click();
  await expect(pagina.getByRole("heading", { name: `Olá, ${adulto.nome}` })).toBeVisible();
});
