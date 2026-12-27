/**
 * E2E da F09-02b (#278): um administrador demo cadastra um canal fictício, registra uma licença e um vídeo pelo hash,
 * vê que ele pode treinar e retira a licença, que bloqueia o vídeo.
 *
 * Só roda no CI: o laboratório não apaga nada, e os registros ficariam no banco local.
 */
import { expect, test } from "@playwright/test";

import { semAdministrador, tornarAdministrador } from "./administrador.mjs";
import { aleatorio, criarConta, novaConta, primeiroAcesso, sufixo } from "./demo";

test.setTimeout(120_000);
test.skip(!process.env.CI, "só no CI: o laboratório não apaga registros");
test.skip(semAdministrador() !== null, semAdministrador() ?? "");

test("canal, licença, vídeo que pode treinar e retirada da licença", async ({ page }) => {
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
  await page.getByRole("link", { name: canal }).click();
  await expect(page.getByRole("heading", { name: canal })).toBeVisible();

  const licenca = page.getByRole("form", { name: "Registrar uma licença" });
  for (const caixa of await licenca.getByRole("checkbox").all()) {
    await caixa.check();
  }
  await licenca.getByLabel("Onde está o documento").fill("pasta fictícia");
  await licenca.getByRole("button", { name: "Registrar a licença" }).click();
  await expect(licenca.getByText(/^Licença registrada\./)).toBeVisible();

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
  await expect(page.getByText("Não pode treinar", { exact: true })).toBeVisible();
  await expect(page.getByText("A licença foi retirada.", { exact: true })).toBeVisible();
});
