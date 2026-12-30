/**
 * E2E da F09-03b (#299): um administrador demo escolhe uma pasta, confirma os vídeos, e o sistema registra os novos com o
 * worker real do hash. Depois marca um vídeo como "não serve" e retira a confirmação da pasta. A extração das poses
 * precisa do modelo, que o CI não tem: a página avisa e só registra.
 *
 * E2E da F09-2c (#299): a chave do coletor, uma busca pedida e cancelada, e um canal incluído pelo link e rejeitado. O CI
 * não tem coletor: nada sai para a internet. Fica no mesmo teste para não criar outra conta: a suíte já usa os 10
 * cadastros ou recuperações por IP que a API aceita por hora.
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

test("pasta confirmada, não serve e retirada; chave do coletor, busca cancelada e canal rejeitado", async ({
  page,
}, info) => {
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
  await expect(page.getByText(/este endereço não tem o modelo de análise/)).toBeVisible();
  await expect(page.getByText("Pode treinar", { exact: true })).toBeVisible();

  // A mesma pasta de novo: não pede outra confirmação nem registra outra vez.
  await campo.setInputFiles(pasta);
  await expect(page.getByText(/^Novos nesta visita: 0\./)).toBeVisible();

  await page.getByRole("button", { name: "Não serve" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Não serve" }).click();
  await expect(page.getByText("Não serve: tem cortes.")).toBeVisible();
  await page.getByRole("button", { name: 'Desfazer o "não serve"' }).click();
  await expect(page.getByText("Pode treinar", { exact: true })).toBeVisible();

  await page.getByText(/^Pastas já confirmadas/).click();
  await page.getByRole("button", { name: "Retirar a confirmação" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Retirar a confirmação" }).click();
  await expect(page.getByText("Pode treinar", { exact: true })).toHaveCount(0);
  await expect(page.getByText("A confirmação da pasta foi retirada.", { exact: true })).toBeVisible();

  // F09-2c: a busca na internet, com a mesma conta.
  await page.getByRole("link", { name: /^Da internet/ }).click();
  await expect(page).toHaveURL(/\?origem=internet$/);
  await expect(page.getByRole("button", { name: "Escolher a pasta" })).toBeHidden();
  const secao = page.getByRole("region", { name: "Da internet", exact: true });
  await expect(secao.getByText("Falta a chave do coletor", { exact: true })).toBeVisible();
  const buscar = secao.getByRole("button", { name: "Buscar vídeos" });
  await expect(buscar).toBeDisabled();
  await secao.getByRole("button", { name: "Criar a chave" }).click();
  await expect(secao.getByText("Copie agora: esta chave não aparece de novo.")).toBeVisible();
  await expect(secao.getByText("Coletor desligado", { exact: true })).toBeVisible();
  await secao.getByRole("button", { name: "Já guardei a chave" }).click();
  await expect(secao.getByText("Copie agora: esta chave não aparece de novo.")).toHaveCount(0);

  await buscar.click();
  await expect(secao.getByText(/^Busca pedida/)).toBeVisible();
  await secao.getByRole("button", { name: "Cancelar a busca" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Cancelar a busca" }).click();
  await expect(secao.getByText(/^Busca cancelada em/)).toBeVisible();

  const apelido = `@demo-${sufixo}`;
  await secao.getByLabel("Incluir um canal pelo link").fill(`https://www.youtube.com/${apelido}`);
  await secao.getByRole("button", { name: "Incluir o canal" }).click();
  await expect(secao.getByRole("heading", { name: apelido })).toBeVisible();
  await expect(secao.getByText(/^Canal ainda não identificado/)).toBeVisible();
  await secao.getByRole("button", { name: "Rejeitar" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Rejeitar" }).click();
  await secao.getByText("Canais já decididos: 1").click();
  await expect(secao.getByText(/^Rejeitado em/)).toBeVisible();

  await secao.getByText("Trocar ou cancelar a chave do coletor", { exact: true }).click();
  await secao.getByRole("button", { name: "Cancelar a chave" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Cancelar a chave" }).click();
  await expect(secao.getByText("Falta a chave do coletor", { exact: true })).toBeVisible();
});
