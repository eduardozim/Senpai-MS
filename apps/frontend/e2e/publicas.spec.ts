/**
 * E2E da F07-03b: cadastro pela tela → link do e-mail em /confirmar-email (token sai da barra, ação só com o clique)
 * → recuperação pela tela → link em /recuperar-senha → nova senha → a senha antiga é recusada e a nova é aceita.
 */
import { expect, test, type Page } from "@playwright/test";

import { emailsAtuais, pastaDosEmails, tokenDoEmail } from "./emails.mjs";

/** Texto aleatório da WebCrypto (sem @types/node): `bytes` bytes em hexadecimal. */
function aleatorio(bytes: number): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(bytes)), (b) => b.toString(16).padStart(2, "0")).join("");
}

const email = `demo-f07-e2e-ui-${Date.now().toString(36)}-${aleatorio(3)}@example.invalid`;
const senha = aleatorio(18);
const novaSenha = aleatorio(18);

test.describe.configure({ mode: "serial" });

async function entrar(pagina: Page, senhaDigitada: string) {
  await pagina.goto("/entrar");
  await pagina.getByLabel("E-mail").fill(email);
  await pagina.getByLabel("Senha").fill(senhaDigitada);
  await pagina.getByRole("button", { name: "Entrar" }).click();
}

test("cadastro pela tela e confirmação pelo link do e-mail", async ({ page }) => {
  const pasta = pastaDosEmails();
  const antes = await emailsAtuais(pasta);
  await page.goto("/entrar");
  await page.getByRole("link", { name: "Criar conta" }).click();
  await expect(page).toHaveURL("/cadastro");
  // A URL muda antes de a tela nova ser desenhada; "E-mail" também existe em Entrar (#198).
  await expect(page.getByRole("heading", { level: 1, name: "Criar conta" })).toBeVisible();
  await page.getByLabel("Nome").fill("Demo F07 E2E UI");
  await page.getByLabel("E-mail", { exact: true }).fill(email);
  await page.getByLabel("Senha").fill(senha);
  await page.getByLabel("Data de nascimento").fill("1990-01-01");
  await page.getByRole("button", { name: "Criar conta" }).click();
  await expect(page.getByRole("status")).toContainText("Confira seu e-mail");

  const token = await tokenDoEmail(pasta, email, antes, "/confirmar-email");
  await page.goto(`/confirmar-email?token=${token}`);
  await expect(page).toHaveURL("/confirmar-email");
  await page.getByRole("button", { name: "Confirmar e-mail" }).click();
  await expect(page.getByRole("status")).toContainText("E-mail confirmado");

  await page.goto(`/confirmar-email?token=${token}`);
  await page.getByRole("button", { name: "Confirmar e-mail" }).click();
  await expect(page.getByRole("alert")).toHaveText("Link inválido, usado ou expirado.");
});

test("recuperação pela tela e nova senha pelo link do e-mail", async ({ page }) => {
  const pasta = pastaDosEmails();
  const antes = await emailsAtuais(pasta);
  await page.goto("/entrar");
  await page.getByRole("link", { name: "Esqueci a senha" }).click();
  await expect(page).toHaveURL("/recuperar");
  // Sem esperar a tela, o preenchimento caía no campo "E-mail" de Entrar, que ainda estava na página (#198).
  await expect(page.getByRole("heading", { level: 1, name: "Esqueci a senha" })).toBeVisible();
  await page.getByLabel("E-mail").fill(email);
  await page.getByRole("button", { name: "Enviar o link" }).click();
  await expect(page.getByRole("status")).toContainText("Se houver conta com este e-mail");

  const token = await tokenDoEmail(pasta, email, antes, "/recuperar-senha");
  await page.goto(`/recuperar-senha?token=${token}`);
  await expect(page).toHaveURL("/recuperar-senha");
  await page.getByLabel("Nova senha", { exact: true }).fill(novaSenha);
  await page.getByLabel("Repita a nova senha").fill(novaSenha);
  await page.getByRole("button", { name: "Definir a nova senha" }).click();
  await expect(page.getByRole("status")).toContainText("Todas as sessões da conta foram encerradas.");

  await entrar(page, senha);
  await expect(page.getByRole("alert")).toHaveText("E-mail ou senha incorretos.");
  await entrar(page, novaSenha);
  await expect(page.getByRole("heading", { name: "Configure a verificação em duas etapas" })).toBeVisible();
});
