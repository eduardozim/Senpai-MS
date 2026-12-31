/**
 * E2E da F07-03a (decisão AA11): site → Entrar → /entrar; senha errada; primeiro acesso com MFA; cookie de sessão
 * `Secure` aceito em http://localhost (S5); Sair; acesso seguinte com verificação; rota protegida sem sessão.
 *
 * F07-08b (#162; HH6), estados de falha com a mesma conta: API indisponível (o navegador corta os pedidos a /api,
 * como com a API fora do ar), sessão revogada em outro navegador e 429 por tentativas na conta, por último, porque
 * bloqueia a conta por 15 minutos.
 */
import { expect, test, type Browser, type Page } from "@playwright/test";

import { passo, totp } from "./totp";

declare const process: { env: Record<string, string | undefined> };

const email = process.env.SENPAI_E2E_EMAIL ?? "";
const senha = process.env.SENPAI_E2E_SENHA ?? "";
let segredo = "";
let passoUsado = -1;

test.describe.configure({ mode: "serial" });
// Cada acesso com código pode esperar o próximo passo TOTP (até 30 s); a sessão revogada faz dois.
test.setTimeout(120_000);

const SEM_CONEXAO = "Sem conexão com o servidor. Confira a internet e tente de novo.";
/** Só os pedidos à API: no servidor de desenvolvimento, os módulos de `src/api/` também têm `/api/` no caminho. */
const daApi = (endereco: URL) => endereco.pathname.startsWith("/api/");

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

  await page.getByLabel("Código", { exact: true }).fill(await codigoNovo(page));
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
  await page.getByLabel("Código", { exact: true }).fill(await codigoNovo(page));
  await page.getByRole("button", { name: "Verificar" }).click();
  await expect(page).toHaveURL("/");
  await expect(page.getByRole("heading", { name: "Olá, Demo F07 E2E" })).toBeVisible();

  await page.getByRole("button", { name: "Recolher o menu" }).click();
  await expect(page.getByRole("button", { name: "Expandir o menu" })).toHaveAttribute("aria-expanded", "false");

  // O código vale por um tempo neste navegador (#316): depois de sair, só a senha.
  await page.getByRole("button", { name: "Sair" }).click();
  await expect(page).toHaveURL("/entrar");
  await preencher(page, senha);
  await expect(page.getByRole("heading", { name: "Olá, Demo F07 E2E" })).toBeVisible();
});

/** Acesso completo (credenciais e código) numa página já em /entrar. */
async function entrarComCodigo(pagina: Page) {
  await preencher(pagina, senha);
  await expect(pagina.getByRole("heading", { name: "Verificação em duas etapas" })).toBeVisible();
  await pagina.getByLabel("Código", { exact: true }).fill(await codigoNovo(pagina));
  await pagina.getByRole("button", { name: "Verificar" }).click();
}

test("API indisponível: o acesso e uma tela com sessão avisam, e Tentar de novo recupera", async ({ page }) => {
  await page.route(daApi, (rota) => rota.abort("connectionrefused"));
  await page.goto("/entrar");
  await preencher(page, senha);
  await expect(page.getByRole("alert")).toHaveText(SEM_CONEXAO);

  await page.unroute(daApi);
  await entrarComCodigo(page);
  await expect(page.getByRole("heading", { name: "Olá, Demo F07 E2E" })).toBeVisible();

  await page.route(daApi, (rota) => rota.abort("connectionrefused"));
  await page.goto("/conta");
  const falha = page.getByRole("alert");
  await expect(falha).toContainText(SEM_CONEXAO);
  await page.unroute(daApi);
  await falha.getByRole("button", { name: "Tentar de novo" }).click();
  await expect(page.getByRole("heading", { name: "Sessões ativas" })).toBeVisible();
});

test("sessão revogada em outro navegador leva de volta a /entrar com o destino", async ({
  page,
  browser,
}: {
  page: Page;
  browser: Browser;
}) => {
  await page.goto("/entrar");
  await entrarComCodigo(page);
  await expect(page.getByRole("heading", { name: "Olá, Demo F07 E2E" })).toBeVisible();
  // Abrir "Conta" consulta os menores (#281). Com a sessão já revogada, só isso levaria a /entrar, antes do destino.
  const menores = page.waitForResponse((resposta) => resposta.url().endsWith("/api/v1/responsaveis/menores"));
  await page.getByRole("button", { name: "Conta" }).click();
  expect((await menores).status()).toBe(200);

  // Outro navegador entra na mesma conta e revoga, pela API, as outras sessões.
  const outro = await browser.newContext({ locale: "pt-BR", baseURL: "http://localhost:5173" });
  const segunda = await outro.newPage();
  await segunda.goto("/entrar");
  await entrarComCodigo(segunda);
  await expect(segunda).toHaveURL("/");
  const revogadas = await segunda.evaluate(async () => {
    const lista = (await (await fetch("/api/v1/auth/sessoes")).json()) as { id: string; atual: boolean }[];
    const outras = lista.filter((sessao) => !sessao.atual);
    const status = await Promise.all(
      outras.map(async (sessao) => (await fetch(`/api/v1/auth/sessoes/${sessao.id}`, { method: "DELETE" })).status),
    );
    return status;
  });
  expect(revogadas.length).toBeGreaterThan(0);
  expect(revogadas.every((status) => status === 204)).toBe(true);
  await outro.close();

  await page.getByRole("link", { name: "Perfil" }).click();
  await expect(page).toHaveURL("/entrar?volta=%2Fconta");
  await expect(page.getByRole("heading", { name: "Entrar" })).toBeVisible();
});

test("429: depois de 5 senhas erradas, a conta pede para esperar", async ({ page }) => {
  await page.goto("/entrar");
  for (let tentativa = 0; tentativa < 5; tentativa += 1) {
    await preencher(page, `${senha}x`);
    await expect(page.getByRole("alert")).toHaveText("E-mail ou senha incorretos.");
  }
  // Nem a senha certa entra enquanto a conta está bloqueada.
  await preencher(page, senha);
  await expect(page.getByRole("alert")).toHaveText("Muitas tentativas. Aguarde um pouco e tente de novo.");
});
