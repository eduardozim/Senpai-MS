/**
 * E2E da F09-03b (#299): um administrador demo escolhe uma pasta, confirma os vídeos, e o sistema registra os novos com o
 * worker real do hash. Depois marca um vídeo como "não serve" e retira a confirmação da pasta. A extração das poses
 * precisa do modelo, que o CI não tem: a página avisa e só registra.
 *
 * Só roda no CI: o laboratório não apaga nada, e os registros ficariam no banco local.
 */
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

import { expect, test } from "@playwright/test";

import { semAdministrador, tornarAdministrador } from "./administrador.mjs";
import { aleatorio, criarConta, novaConta, primeiroAcesso, sufixo } from "./demo";

test.setTimeout(120_000);
test.skip(!process.env.CI, "só no CI: o laboratório não apaga registros");
test.skip(semAdministrador() !== null, semAdministrador() ?? "");

test("pasta confirmada, vídeos registrados, não serve e retirada da confirmação", async ({ page }, info) => {
  const admin = novaConta("lab", "Demo F09 Administrador");
  const nome = `Lutas Demo F09 ${sufixo}`;
  await criarConta(admin);
  await tornarAdministrador(admin.email);
  await page.goto("/entrar");
  await primeiroAcesso(page, admin);

  await page.getByRole("button", { name: "Treinamento do Modelo" }).click();
  await page.getByRole("link", { name: "Treinamento de IA" }).click();
  await expect(page.getByRole("button", { name: "Escolher a pasta" })).toBeVisible();

  const pasta = info.outputPath(nome);
  mkdirSync(path.join(pasta, "sub"), { recursive: true });
  const conteudo = aleatorio(32);
  writeFileSync(path.join(pasta, "luta.mp4"), conteudo);
  writeFileSync(path.join(pasta, "sub", "copia.mp4"), conteudo);
  writeFileSync(path.join(pasta, "notas.txt"), "fora");
  // O seletor do sistema não abre no teste: vai pelo campo comum, o mesmo do Firefox e do Safari.
  const campo = page.getByLabel("Pasta dos vídeos, com as subpastas");
  await campo.setInputFiles(pasta);

  const confirmacao = page.getByRole("region", { name: `Confirme os vídeos da pasta "${nome}"` });
  const confirmar = confirmacao.getByRole("button", { name: "Confirmar e começar" });
  await expect(confirmar).toBeDisabled();
  await confirmacao.getByRole("checkbox").check();
  await confirmar.click();
  await expect(page.getByText(/^Novos nesta visita: 1\./)).toBeVisible();
  await expect(page.getByText("Repetidos na pasta: 1")).toBeVisible();
  await expect(page.getByText("Arquivos que não são vídeo e ficaram de fora: 1.")).toBeVisible();
  await expect(page.getByText(/ele não tem o modelo de análise/)).toBeVisible();
  await expect(page.getByText("Pode treinar", { exact: true })).toBeVisible();

  // A mesma pasta de novo: não pede outra confirmação nem registra outra vez.
  await campo.setInputFiles(pasta);
  await expect(page.getByText(/^Novos nesta visita: 0\./)).toBeVisible();

  await page.getByRole("button", { name: "Não serve" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Não serve" }).click();
  await expect(page.getByText("Não serve: tem cortes.")).toBeVisible();
  await page.getByRole("button", { name: 'Desfazer o "não serve"' }).click();
  await expect(page.getByText("Pode treinar", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Retirar a confirmação" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Retirar a confirmação" }).click();
  await expect(page.getByText("Pode treinar", { exact: true })).toHaveCount(0);
  await expect(page.getByText("A confirmação da pasta foi retirada.", { exact: true })).toBeVisible();
});
