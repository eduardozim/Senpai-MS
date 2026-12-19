/**
 * E2E da F07-04b (#141): um administrador demo cria o dojo com ele mesmo de gestor e aceita o convite pelo link do
 * e-mail; renomeia o dojo e convida um kendoca; o kendoca abre o link sem sessão (o token não vai para o endereço),
 * faz o primeiro acesso, aceita e concede o consentimento de serviço; o gestor troca o papel dele, encerra o vínculo
 * e vê a auditoria. Cria duas contas demo e torna uma delas administradora no banco local.
 */
import { expect, test, type Browser, type Page } from "@playwright/test";

import { semAdministrador, tornarAdministrador } from "./administrador.mjs";
import { emailsAtuais, pastaDosEmails, tokenDoEmail } from "./emails.mjs";
import { passo, totp } from "./totp";

const SISTEMA = "http://localhost:5173";

function aleatorio(bytes: number): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(bytes)), (b) => b.toString(16).padStart(2, "0")).join("");
}

interface Conta {
  email: string;
  senha: string;
  nome: string;
  segredo: string;
  passoUsado: number;
}

const sufixo = `${Date.now().toString(36)}-${aleatorio(3)}`;
const gestor: Conta = {
  email: `demo-f07-e2e-adm-${sufixo}@example.invalid`,
  senha: aleatorio(18),
  nome: "Demo F07 Gestor",
  segredo: "",
  passoUsado: -1,
};
const aluno: Conta = {
  email: `demo-f07-e2e-aluno-${sufixo}@example.invalid`,
  senha: aleatorio(18),
  nome: "Demo F07 Aluno",
  segredo: "",
  passoUsado: -1,
};
const nomeDojo = `Dojo Demo F07 ${sufixo}`;
let dojoId = "";
let paginaGestor: Page;
let paginaAluno: Page;

test.describe.configure({ mode: "serial" });
test.setTimeout(120_000);
test.skip(semAdministrador() !== null, semAdministrador() ?? "");

async function chamar(caminho: string, corpo: unknown, esperado: number) {
  const resposta = await fetch(`${SISTEMA}/api/v1${caminho}`, {
    method: "POST",
    headers: { "content-type": "application/json", origin: SISTEMA },
    body: JSON.stringify(corpo),
  });
  expect(resposta.status, caminho).toBe(esperado);
}

async function codigoNovo(conta: Conta): Promise<string> {
  while (passo() === conta.passoUsado) {
    await new Promise((fim) => setTimeout(fim, 1000));
  }
  conta.passoUsado = passo();
  return totp(conta.segredo, conta.passoUsado);
}

async function criarConta(conta: Conta) {
  const pasta = pastaDosEmails();
  const antes = await emailsAtuais(pasta);
  await chamar(
    "/auth/cadastro",
    { email: conta.email, senha: conta.senha, nome: conta.nome, data_nascimento: "1980-02-02" },
    202,
  );
  await chamar(
    "/auth/email/confirmar",
    { token: await tokenDoEmail(pasta, conta.email, antes, "/confirmar-email") },
    200,
  );
}

/** Primeiro acesso pela tela, já em /entrar: credenciais, MFA e códigos de recuperação. */
async function primeiroAcesso(page: Page, conta: Conta) {
  await page.getByLabel("E-mail").fill(conta.email);
  await page.getByLabel("Senha").fill(conta.senha);
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page.getByRole("heading", { name: "Configure a verificação em duas etapas" })).toBeVisible();
  conta.segredo = ((await page.locator("code").textContent()) ?? "").replace(/\s/g, "");
  await page.getByLabel("Código").fill(await codigoNovo(conta));
  await page.getByRole("button", { name: "Ativar" }).click();
  await page.getByRole("checkbox", { name: "Guardei os códigos num lugar seguro" }).check();
  await page.getByRole("button", { name: "Continuar" }).click();
}

test.beforeAll(async ({ browser }: { browser: Browser }) => {
  await criarConta(gestor);
  await criarConta(aluno);
  await tornarAdministrador(gestor.email);
  paginaGestor = await (await browser.newContext({ locale: "pt-BR", baseURL: SISTEMA })).newPage();
  paginaAluno = await (await browser.newContext({ locale: "pt-BR", baseURL: SISTEMA })).newPage();
});

test("o administrador cria o dojo e aceita o convite de gestor pelo link", async () => {
  await paginaGestor.goto("/entrar");
  await primeiroAcesso(paginaGestor, gestor);
  await expect(paginaGestor.getByRole("heading", { name: `Olá, ${gestor.nome}` })).toBeVisible();
  await expect(paginaGestor.getByRole("link", { name: "Dojo" })).toHaveCount(0);

  // Criar dojo é tela da F07-07: aqui vai pela API, de dentro da página, com o cookie da sessão.
  const pasta = pastaDosEmails();
  const antes = await emailsAtuais(pasta);
  const criado = await paginaGestor.evaluate(
    async ([nome, email]) => {
      const resposta = await fetch("/api/v1/dojos", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ nome, gestor_email: email }),
      });
      return { status: resposta.status, corpo: (await resposta.json()) as { id: string } };
    },
    [nomeDojo, gestor.email],
  );
  expect(criado.status).toBe(201);
  dojoId = criado.corpo.id;

  const token = await tokenDoEmail(pasta, gestor.email, antes, "/convite");
  await paginaGestor.goto(`/convite?token=${token}`);
  await expect(paginaGestor).toHaveURL("/convite/aceitar");
  await paginaGestor.getByRole("button", { name: "Aceitar o convite" }).click();
  await expect(paginaGestor).toHaveURL(`/dojo/${dojoId}`);
  await expect(paginaGestor.getByRole("heading", { name: nomeDojo })).toBeVisible();
  await expect(paginaGestor.getByRole("link", { name: "Auditoria" })).toBeVisible();
});

test("o gestor renomeia o dojo e convida um kendoca", async () => {
  await paginaGestor.getByLabel("Nome", { exact: true }).fill(`${nomeDojo} renomeado`);
  await paginaGestor.getByRole("button", { name: "Salvar" }).click();
  await expect(paginaGestor.getByRole("heading", { name: `${nomeDojo} renomeado` })).toBeVisible();

  await paginaGestor.getByRole("link", { name: "Convites" }).click();
  await paginaGestor.getByLabel("E-mail").fill(aluno.email);
  await paginaGestor.getByLabel("Papel").selectOption("kendoca");
  await paginaGestor.getByRole("button", { name: "Enviar o convite" }).click();
  await expect(paginaGestor.getByText(`Convite enviado para ${aluno.email}.`)).toBeVisible();
  await expect(paginaGestor.getByText(aluno.email, { exact: true })).toBeVisible();
});

test("o kendoca aceita pelo link sem sessão e concede o consentimento de serviço", async () => {
  const pasta = pastaDosEmails();
  const token = await tokenDoEmail(pasta, aluno.email, new Set(), "/convite");
  await paginaAluno.goto(`/convite?token=${token}`);
  await expect(paginaAluno).toHaveURL("/entrar?volta=%2Fconvite%2Faceitar");
  expect(paginaAluno.url()).not.toContain(token);
  await primeiroAcesso(paginaAluno, aluno);
  await expect(paginaAluno).toHaveURL("/convite/aceitar");
  await paginaAluno.getByRole("button", { name: "Aceitar o convite" }).click();

  await expect(paginaAluno).toHaveURL("/conta/consentimentos");
  const painel = paginaAluno.getByRole("region", { name: `${nomeDojo} renomeado` });
  await expect(paginaAluno.getByText("Os termos são rascunho, sem validação jurídica.")).toBeVisible();
  await painel.getByRole("button", { name: "Conceder" }).first().click();
  await expect(painel.getByText(/Concedido em/)).toBeVisible();
});

test("o gestor troca o papel do kendoca, encerra o vínculo e vê a auditoria", async () => {
  await paginaGestor.goto(`/dojo/${dojoId}/membros`);
  const item = paginaGestor.getByRole("listitem").filter({ hasText: aluno.nome });
  await item.getByLabel(`Novo papel de ${aluno.nome}`).selectOption("professor");
  await item.getByRole("button", { name: "Trocar o papel" }).click();
  await paginaGestor.getByRole("dialog").getByRole("button", { name: "Trocar o papel" }).click();
  await expect(item.getByText(/^Professor desde/)).toBeVisible();

  await item.getByRole("button", { name: "Encerrar o vínculo" }).click();
  await paginaGestor.getByRole("dialog").getByRole("button", { name: "Encerrar o vínculo" }).click();
  await expect(paginaGestor.getByRole("listitem").filter({ hasText: aluno.nome })).toHaveCount(0);

  await paginaGestor.getByRole("link", { name: "Auditoria" }).click();
  // Os registros ficam em itens de lista; o filtro de ação tem opções com os mesmos textos.
  const registros = paginaGestor.getByRole("main").getByRole("listitem");
  await expect(registros.filter({ hasText: "Papel trocado" }).first()).toBeVisible();
  await expect(registros.filter({ hasText: "Vínculo encerrado" }).first()).toBeVisible();
  await expect(registros.filter({ hasText: "Convite aceito" }).first()).toBeVisible();
});
