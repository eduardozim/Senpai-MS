/**
 * E2E da F07-03a (decisão AA11): site → Entrar → /entrar; senha errada; primeiro acesso com MFA; cookie de sessão
 * `Secure` aceito em http://localhost (S5); Sair; acesso seguinte com verificação; rota protegida sem sessão.
 */
import { expect, test, type Page } from "@playwright/test";

import { passo, totp } from "./totp";

declare const process: { env: Record<string, string | undefined> };

const email = process.env.SENPAI_E2E_EMAIL ?? "";
const senha = process.env.SENPAI_E2E_SENHA ?? "";
let segredo = "";
let passoUsado = -1;

test.describe.configure({ mode: "serial" });

async function preencher(pagina: Page, senhaDigitada: string) {
  await pagina.getByLabel("E-mail").fill(email);
  await pagina.getByLabel("Senha").fill(senhaDigitada);
  await pagina.getByRole("button", { name: "Entrar" }).click();
}

/** Código do próximo passo ainda não usado: o servidor pode recusar o mesmo código duas vezes. */
async function codigoNovo(pagina: Page): Promise<string> {
  while (passo() === passoUsado) {
    await pagina.waitForTimeout(1000);
  }
  passoUsado = passo();
  return totp(segredo, passoUsado);
}

test("a homepage leva à tela de acesso do sistema", async ({ page }) => {
  await page.goto("http://localhost:5175/");
  await page.getByRole("link", { name: "Entrar" }).click();
  await expect(page).toHaveURL("http://localhost:5173/entrar");
  await expect(page.getByRole("heading", { name: "Entrar" })).toBeVisible();
  await expect(page.getByRole("note")).toContainText("Ambiente de Desenvolvimento");
});

test("rota protegida sem sessão vai para /entrar com o destino", async ({ page }) => {
  await page.goto("/?aba=1");
  await expect(page).toHaveURL("/entrar?volta=%2F%3Faba%3D1");
});

test("senha errada mostra o motivo", async ({ page }) => {
  await page.goto("/entrar");
  await preencher(page, `${senha}x`);
  await expect(page.getByRole("alert")).toHaveText("E-mail ou senha incorretos.");
});

test("primeiro acesso: MFA, códigos de recuperação, cookie Secure (S5) e Sair", async ({ page, context }) => {
  await page.goto("/entrar?volta=%2F%3Faba%3D1");
  await preencher(page, senha);
  await expect(page.getByRole("heading", { name: "Configure a verificação em duas etapas" })).toBeVisible();
  await expect(page.getByRole("img", { name: "QR code para o aplicativo autenticador" })).toBeVisible();
  segredo = ((await page.locator("code").textContent()) ?? "").replace(/\s/g, "");
  expect(segredo).toMatch(/^[A-Z2-7]+$/);

  await page.getByLabel("Código").fill(await codigoNovo(page));
  await page.getByRole("button", { name: "Ativar" }).click();
  await expect(page.getByRole("heading", { name: "Códigos de recuperação" })).toBeVisible();
  await expect(page.getByRole("listitem")).not.toHaveCount(0);

  // S5: o navegador guardou o cookie de sessão Secure, HttpOnly e SameSite=Strict em http://localhost.
  const sessao = (await context.cookies()).find((cookie) => cookie.name === "senpai_sessao");
  expect(sessao).toMatchObject({ secure: true, httpOnly: true, sameSite: "Strict", path: "/api" });

  await page.getByRole("checkbox", { name: "Guardei os códigos num lugar seguro" }).check();
  await page.getByRole("button", { name: "Continuar" }).click();
  await expect(page).toHaveURL("/?aba=1");
  await expect(page.getByRole("heading", { name: "Olá, Demo F07 E2E" })).toBeVisible();
  await expect(page.getByText("Você ainda não tem vínculo com um dojo.")).toBeVisible();

  await page.getByRole("button", { name: "Sair" }).click();
  await expect(page).toHaveURL("/entrar");
  await page.goto("/");
  await expect(page).toHaveURL("/entrar");
});

test("acesso seguinte: verificação do código", async ({ page }) => {
  await page.goto("/entrar");
  await preencher(page, senha);
  await expect(page.getByRole("heading", { name: "Verificação em duas etapas" })).toBeVisible();
  await page.getByLabel("Código").fill(await codigoNovo(page));
  await page.getByRole("button", { name: "Verificar" }).click();
  await expect(page).toHaveURL("/");
  await expect(page.getByRole("heading", { name: "Olá, Demo F07 E2E" })).toBeVisible();

  await page.getByRole("button", { name: "Recolher o menu" }).click();
  await expect(page.getByRole("button", { name: "Expandir o menu" })).toHaveAttribute("aria-expanded", "false");
});
