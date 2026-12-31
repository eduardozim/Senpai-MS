/**
 * Contas demo dos E2E das telas do dojo e do ensino (F07-04): cadastro e confirmação pela API, primeiro acesso
 * pela tela, com MFA, e o dojo criado pela API (a tela de criar dojo é da F07-07). Os e-mails são `demo-f07-*`.
 */
import { expect, type Page } from "@playwright/test";

import { descreverFalha, emailsAtuais, pastaDosEmails, tokenDoEmail } from "./emails.mjs";
import { passo, totp } from "./totp";

export const SISTEMA = "http://localhost:5173";

export function aleatorio(bytes: number): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(bytes)), (b) => b.toString(16).padStart(2, "0")).join("");
}

export interface Conta {
  email: string;
  senha: string;
  nome: string;
  segredo: string;
  passoUsado: number;
}

export const sufixo = `${Date.now().toString(36)}-${aleatorio(3)}`;

/** `rotulo` entra no e-mail (`demo-f07-e2e-<rotulo>-<sufixo>@example.invalid`). */
export const novaConta = (rotulo: string, nome: string): Conta => ({
  email: `demo-f07-e2e-${rotulo}-${sufixo}@example.invalid`,
  senha: aleatorio(18),
  nome,
  segredo: "",
  passoUsado: -1,
});

async function chamar(caminho: string, corpo: unknown, esperado: number) {
  const resposta = await fetch(`${SISTEMA}/api/v1${caminho}`, {
    method: "POST",
    headers: { "content-type": "application/json", origin: SISTEMA },
    body: JSON.stringify(corpo),
  });
  expect(resposta.status, await descreverFalha(resposta, caminho, esperado)).toBe(esperado);
}

async function codigoNovo(conta: Conta): Promise<string> {
  while (passo() === conta.passoUsado) {
    await new Promise((fim) => setTimeout(fim, 1000));
  }
  conta.passoUsado = passo();
  return totp(conta.segredo, conta.passoUsado);
}

export async function criarConta(conta: Conta) {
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
export async function primeiroAcesso(page: Page, conta: Conta) {
  await page.getByLabel("E-mail").fill(conta.email);
  await page.getByLabel("Senha").fill(conta.senha);
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page.getByRole("heading", { name: "Configure a verificação em duas etapas" })).toBeVisible();
  conta.segredo = ((await page.locator("code").textContent()) ?? "").replace(/\s/g, "");
  await page.getByLabel("Código", { exact: true }).fill(await codigoNovo(conta));
  await page.getByRole("button", { name: "Ativar" }).click();
  await page.getByRole("checkbox", { name: "Guardei os códigos num lugar seguro" }).check();
  await page.getByRole("button", { name: "Continuar" }).click();
}

/**
 * O administrador, já com sessão em `page`, cria o dojo com ele mesmo de gestor pela API, de dentro da página, com
 * o cookie da sessão, e aceita o convite pelo link do e-mail. Devolve o id do dojo.
 */
export async function criarDojoComoGestor(page: Page, nome: string, email: string): Promise<string> {
  const pasta = pastaDosEmails();
  const antes = await emailsAtuais(pasta);
  const criado = await page.evaluate(
    async ([nomeDojo, gestor]) => {
      const resposta = await fetch("/api/v1/dojos", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ nome: nomeDojo, gestor_email: gestor }),
      });
      return { status: resposta.status, corpo: (await resposta.json()) as { id: string } };
    },
    [nome, email],
  );
  expect(criado.status).toBe(201);
  const token = await tokenDoEmail(pasta, email, antes, "/convite");
  await page.goto(`/convite?token=${token}`);
  await expect(page).toHaveURL("/convite/aceitar");
  await page.getByRole("button", { name: "Aceitar o convite" }).click();
  await expect(page).toHaveURL(`/dojo/${criado.corpo.id}`);
  return criado.corpo.id;
}
