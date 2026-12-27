/**
 * E2E da lista de contas (#281, etapa 2b): o administrador acha uma conta sem dojo pela busca, suspende e reativa.
 * Depois, como gestor de um dojo novo, abre a lista do dojo pelo endereço.
 *
 * Só roda no CI, para não deixar contas e dojos demo no banco local.
 */
import { expect, test } from "@playwright/test";

import { semAdministrador, tornarAdministrador } from "./administrador.mjs";
import { criarConta, criarDojoComoGestor, novaConta, primeiroAcesso, sufixo } from "./demo";

test.setTimeout(120_000);
test.skip(!process.env.CI, "só no CI: as contas demo ficariam no banco local");
test.skip(semAdministrador() !== null, semAdministrador() ?? "");

test("busca, suspensão e reativação na lista da plataforma, e a lista do dojo", async ({ page }) => {
  const admin = novaConta("contas-adm", "Demo Contas Administrador");
  const pessoa = novaConta("contas-pes", "Demo Contas Pessoa");
  await criarConta(admin);
  await criarConta(pessoa);
  await tornarAdministrador(admin.email);
  await page.goto("/entrar");
  await primeiroAcesso(page, admin);

  await page.getByRole("button", { name: "Administração" }).click();
  await page.getByRole("link", { name: "Contas", exact: true }).click();
  await expect(page).toHaveURL("/admin/contas");
  await page.getByLabel("Nome ou e-mail").fill(pessoa.email);
  await page.getByLabel("Dojo", { exact: true }).selectOption({ label: "Sem dojo" });
  await page.getByRole("button", { name: "Buscar" }).click();
  await expect(page.getByText("Contas na lista: 1", { exact: true })).toBeVisible();
  await expect(page).toHaveURL("/admin/contas");

  const linha = page.getByRole("row", { name: pessoa.nome });
  for (const [acao, oposta] of [
    ["Suspender a conta", "Reativar a conta"],
    ["Reativar a conta", "Suspender a conta"],
  ] as const) {
    await linha.getByRole("button", { name: acao }).click();
    await page.getByRole("dialog").getByRole("button", { name: acao }).click();
    await expect(linha.getByRole("button", { name: oposta })).toBeVisible();
  }

  const dojo = await criarDojoComoGestor(page, `Dojo Demo Contas ${sufixo}`, admin.email);
  await page.goto(`/dojo/${dojo}/contas`);
  const propria = page.getByRole("table", { name: "Contas" }).getByRole("row", { name: admin.nome });
  await expect(propria).toContainText(admin.email);
  await expect(propria).toContainText("Gestor");
});
