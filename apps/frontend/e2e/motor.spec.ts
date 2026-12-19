/**
 * E2E da F07-05a (#147; decisões DD2, DD4 e DD5): o motor abre o modelo real no navegador, pelo servidor de
 * desenvolvimento, com o SHA-256 conferido e a página isolada entre origens; a tela mostra o modo (WebGPU ou CPU) e,
 * na CPU, o motivo. Sem o `.onnx` local (decisão D3 da F04), o teste é pulado sem criar conta.
 */
import { expect, test } from "@playwright/test";

import { criarConta, novaConta, primeiroAcesso, SISTEMA } from "./demo";

test.setTimeout(120_000);

test("o motor abre o modelo real e mostra o modo e o motivo", async ({ page }) => {
  const config = (await (await fetch(`${SISTEMA}/config.json`)).json()) as Record<string, unknown>;
  test.skip(!("modelo" in config), "sem o modelo local em models/pose/yolo26 (decisão D3)");

  const conta = novaConta("motor", "Demo F07 Motor");
  await criarConta(conta);
  await page.goto("/entrar");
  await primeiroAcesso(page, conta);
  await expect(page.getByRole("heading", { name: `Olá, ${conta.nome}` })).toBeVisible();

  await page.getByRole("link", { name: "Motor de análise" }).click();
  await expect(page).toHaveURL("/motor");
  expect(await page.evaluate(() => crossOriginIsolated)).toBe(true);
  await page.getByRole("button", { name: "Preparar o motor" }).click();

  const modo = page
    .getByRole("status")
    .filter({ hasText: /^(WebGPU \(placa de vídeo\)|CPU \(WebAssembly\), mais lento)$/ });
  await expect(modo).toBeVisible({ timeout: 90_000 });
  const texto = (await modo.textContent()) ?? "";
  test.info().annotations.push({ type: "modo", description: texto });
  if (texto.startsWith("CPU")) {
    await expect(page.getByText("Por que a CPU")).toBeVisible();
  }
  await expect(page.getByRole("alert")).toHaveCount(0);

  await page.getByRole("button", { name: "Encerrar o motor" }).click();
  await expect(page.getByRole("button", { name: "Preparar o motor" })).toBeVisible();
});
