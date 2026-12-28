/**
 * E2E da F09-02b (#278): um administrador demo cadastra um canal fictício, registra uma licença e um vídeo pelo hash,
 * vê que ele pode treinar e retira a licença, que bloqueia o vídeo. Antes disso, importa uma pasta (F09-03b, #299), com
 * o worker real do hash, e marca um vídeo como "não serve". A extração das poses precisa do modelo, que o CI não tem.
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

test("canal, licença, pasta importada, vídeo que pode treinar e retirada da licença", async ({ page }, info) => {
  const admin = novaConta("lab", "Demo F09 Administrador");
  const canal = `Canal Demo F09 ${sufixo}`;
  await criarConta(admin);
  await tornarAdministrador(admin.email);
  await page.goto("/entrar");
  await primeiroAcesso(page, admin);

  await page.getByRole("button", { name: "Treinamento do Modelo" }).click();
  await page.getByRole("link", { name: "Treinamento de IA" }).click();
  await page.getByLabel("Nome", { exact: true }).fill(canal);
  await page.getByRole("button", { name: "Cadastrar" }).click();
  // Um canal cadastrado errado: corrige o nome e apaga (CA1 e CA2, #299).
  await expect(page.getByRole("link", { name: canal })).toBeVisible();
  const errado = `${canal} errado`;
  await page.getByLabel("Nome", { exact: true }).fill(errado);
  await page.getByRole("button", { name: "Cadastrar" }).click();
  await page.getByRole("link", { name: errado }).click();
  await page.getByRole("button", { name: "Corrigir" }).click();
  await page.getByLabel("Nome", { exact: true }).fill(`${errado} 2`);
  await page.getByRole("button", { name: "Salvar" }).click();
  await expect(page.getByRole("heading", { name: `${errado} 2` })).toBeVisible();
  await page.getByRole("button", { name: "Apagar" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Apagar" }).click();
  await expect(page.getByRole("heading", { name: "Canais e gravações próprias" })).toBeVisible();
  await expect(page.getByRole("link", { name: errado })).toHaveCount(0);

  await page.getByRole("link", { name: canal }).click();
  await expect(page.getByRole("heading", { name: canal })).toBeVisible();

  const licenca = page.getByRole("form", { name: "Registrar uma licença" });
  for (const caixa of await licenca.getByRole("checkbox").all()) {
    await caixa.check();
  }
  await licenca.getByLabel("Onde está o documento").fill("pasta fictícia");
  await licenca.getByRole("button", { name: "Registrar a licença" }).click();
  await expect(licenca.getByText(/^Licença registrada\./)).toBeVisible();

  const pasta = info.outputPath("videos");
  mkdirSync(path.join(pasta, "sub"), { recursive: true });
  const conteudo = aleatorio(32);
  const daPasta = `imp${aleatorio(4)}`;
  writeFileSync(path.join(pasta, `Luta [${daPasta}].mp4`), conteudo);
  writeFileSync(path.join(pasta, "sub", "copia.mp4"), conteudo);
  writeFileSync(path.join(pasta, "notas.txt"), "fora");
  await page.getByRole("link", { name: "Importar uma pasta" }).click();
  await page.getByLabel("Pasta dos vídeos").setInputFiles(pasta);
  await expect(page.getByRole("heading", { name: "Vídeos novos: 1" })).toBeVisible();
  await expect(page.getByText("Repetidos na pasta: 1")).toBeVisible();
  // Dos dois arquivos iguais, o navegador escolhe qual vem primeiro: o link vale para qualquer um.
  await page.getByLabel("Link do vídeo no YouTube ou ID").fill(daPasta);
  await page.getByRole("button", { name: "Registrar (1)" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Registrar (1)" }).click();
  await expect(page.getByText("Registrado", { exact: true })).toBeVisible();
  await page.getByLabel("Pasta dos vídeos").setInputFiles(pasta);
  await expect(page.getByText("Já registrados: 1")).toBeVisible();
  await page.getByRole("link", { name: `Voltar a ${canal}` }).click();
  await page.getByRole("button", { name: "Não serve" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Não serve" }).click();
  await expect(page.getByText("Não serve: tem cortes.")).toBeVisible();

  const video = page.getByRole("form", { name: "Registrar um vídeo" });
  await expect(video.getByLabel("Licença")).not.toHaveValue("");
  await video.getByLabel("Arquivo do vídeo").setInputFiles({
    name: "ficticio.mp4",
    mimeType: "video/mp4",
    buffer: Buffer.from(aleatorio(32)),
  });
  await video.getByLabel("Link do vídeo no YouTube ou ID").fill(`https://youtu.be/e2e${aleatorio(4)}`);
  await video.getByRole("button", { name: "Registrar o vídeo" }).click();
  await expect(page.getByText("Pode treinar", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Retirar a licença" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Retirar a licença" }).click();
  await expect(page.getByText("Pode treinar", { exact: true })).toHaveCount(0);
  await expect(page.getByText("A licença foi retirada.", { exact: true })).toHaveCount(2);
});
