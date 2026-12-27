/**
 * Fumaça do nginx (F07-08b, #162; HH6): o site (`senpai_site`, 8090) e o sistema (`senpai_web`, 8091) do Compose,
 * com o build de produção. Confere os cabeçalhos da F07-08a (HH3), o cache, a configuração por volume (Y7) e a API
 * encaminhada na mesma origem. Não cria conta: o acesso usa um e-mail sem conta.
 *
 * Sem o perfil `web` no ar, os testes são pulados com o motivo; com `SENPAI_E2E_EXIGIR_NGINX=1` (no CI), falham.
 */
import { expect, test } from "@playwright/test";

declare const process: { env: Record<string, string | undefined> };

const SISTEMA = process.env.SENPAI_E2E_WEB ?? "http://localhost:8091";
const SITE = process.env.SENPAI_E2E_SITE ?? "http://localhost:8090";
const MOTIVO = "suba o perfil web do Compose (docs/SETUP.md, seção 17)";

test.describe.configure({ mode: "serial" });

test.beforeAll(async () => {
  const noAr = async (endereco: string) => {
    try {
      return (await fetch(endereco)).ok;
    } catch {
      return false;
    }
  };
  const disponivel = (await noAr(`${SISTEMA}/config.json`)) && (await noAr(`${SITE}/config.json`));
  if (!disponivel && process.env.SENPAI_E2E_EXIGIR_NGINX === "1") {
    throw new Error(`e2e: o site ou o sistema do Compose não respondeu; ${MOTIVO}`);
  }
  test.skip(!disponivel, MOTIVO);
});

test("sistema: cabeçalhos, configuração, arquivos com hash e API na mesma origem", async ({ request }) => {
  const pagina = await request.get(`${SISTEMA}/entrar`);
  expect(pagina.status()).toBe(200);
  const cabecalhos = pagina.headers();
  expect(cabecalhos["content-security-policy"]).toContain("frame-ancestors 'none'");
  expect(cabecalhos["content-security-policy"]).toContain("script-src 'self'");
  expect(cabecalhos).toMatchObject({
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "x-frame-options": "DENY",
    "x-robots-tag": "noindex, nofollow",
    "cross-origin-opener-policy": "same-origin",
    "cross-origin-embedder-policy": "require-corp",
    "cache-control": "no-cache",
    // A câmera só na própria origem, para a luta ao vivo (F08-06b, V9).
    "permissions-policy": "camera=(self), microphone=(), geolocation=(), payment=()",
  });
  expect(cabecalhos.server).toBe("nginx");

  const [script] = /\/assets\/[\w.-]+\.js/.exec(await pagina.text()) ?? [];
  expect(script).toBeDefined();
  const arquivo = await request.get(`${SISTEMA}${String(script)}`);
  expect(arquivo.status()).toBe(200);
  expect(arquivo.headers()["cache-control"]).toBe("public, max-age=31536000, immutable");

  const config = await request.get(`${SISTEMA}/config.json`);
  expect(config.headers()["cache-control"]).toBe("no-cache");
  expect(await config.json()).toMatchObject({ ambiente: "dev" });

  const saude = await request.get(`${SISTEMA}/api/v1/health`);
  expect(saude.status()).toBe(200);

  // O gancho interno do gateway RTSP não passa pelo nginx (F08-08b, #233): sem o bloqueio, a API responderia 401.
  const interno = await request.post(`${SISTEMA}/api/v1/interno/gateway/autorizar`, { data: {} });
  expect(interno.status()).toBe(404);
});

test("sistema: a página aberta por 127.0.0.1 leva a localhost; a API não é desviada", async ({ request }) => {
  const porNumero = SISTEMA.replace("//localhost", "//127.0.0.1");
  test.skip(porNumero === SISTEMA, "o sistema não está em localhost");
  const desvio = await request.get(`${porNumero}/entrar?volta=%2Fconta`, { maxRedirects: 0 });
  expect(desvio.status()).toBe(302);
  expect(desvio.headers().location).toBe(`${SISTEMA}/entrar?volta=%2Fconta`);
  expect((await request.get(`${porNumero}/api/v1/health`, { maxRedirects: 0 })).status()).toBe(200);
});

test("sistema: rota protegida e acesso recusado pela API, pelo nginx", async ({ page }) => {
  await page.goto(`${SISTEMA}/conta`);
  await expect(page).toHaveURL(`${SISTEMA}/entrar?volta=%2Fconta`);
  await expect(page.getByRole("note")).toContainText("Ambiente de Desenvolvimento");
  // O Origin do nginx precisa estar em SENPAI_API_ORIGENS: senão, a resposta seria outra (origem-recusada).
  await page.getByLabel("E-mail").fill("demo-f07-e2e-nginx-sem-conta@example.invalid");
  await page.getByLabel("Senha").fill("uma senha qualquer para o teste");
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page.getByRole("alert")).toHaveText("E-mail ou senha incorretos.");
});

test("site: cabeçalhos, noindex só na subpágina e link para o sistema", async ({ page, request }) => {
  const inicio = await request.get(`${SITE}/`);
  expect(inicio.status()).toBe(200);
  expect(inicio.headers()["content-security-policy"]).toContain("frame-ancestors 'none'");
  expect(inicio.headers()["x-robots-tag"]).toBeUndefined();
  expect(inicio.headers()["permissions-policy"]).toBe("camera=(), microphone=(), geolocation=(), payment=()");
  const ambientes = await request.get(`${SITE}/ambientes/`);
  expect(ambientes.status()).toBe(200);
  expect(ambientes.headers()["x-robots-tag"]).toBe("noindex, nofollow");

  await page.goto(`${SITE}/`);
  await page.getByRole("link", { name: "Entrar" }).click();
  await expect(page).toHaveURL(`${SISTEMA}/entrar`);
  await expect(page.getByRole("heading", { name: "Entrar" })).toBeVisible();
});

/** Páginas públicas do site (#184) e o título principal de cada uma. */
const PAGINAS_SITE = [
  { caminho: "/", titulo: "Seu Kendo, visto em detalhes.", nav: null },
  { caminho: "/tecnologia/", titulo: "Pose no navegador, regras do kendo no resultado.", nav: "Tecnologia" },
  { caminho: "/metodologia/", titulo: "O SenpAI apoia. O sensei ensina.", nav: "Metodologia" },
  { caminho: "/dojo/", titulo: "A evolução do dojo, semana a semana.", nav: "Dojo" },
] as const;

// #192: um build já saiu com as páginas em branco (o React quebrava no navegador) e respostas 200 com os cabeçalhos
// certos. Por isso o teste abre cada página no navegador e exige o título e nenhum erro de JavaScript.
test("site: as páginas abrem renderizadas, com navegação e sem erro no navegador", async ({ page, request }) => {
  const erros: string[] = [];
  page.on("pageerror", (erro) => erros.push(erro.message));

  for (const { caminho, titulo, nav } of PAGINAS_SITE) {
    const resposta = await request.get(`${SITE}${caminho}`);
    expect(resposta.status(), caminho).toBe(200);
    expect(resposta.headers()["content-security-policy"], caminho).toContain("frame-ancestors 'none'");
    expect(resposta.headers()["x-robots-tag"], caminho).toBeUndefined();

    await page.goto(`${SITE}${caminho}`);
    await expect(page.getByRole("heading", { level: 1 }), caminho).toHaveText(titulo);
    const navegacao = page.getByRole("navigation", { name: "Páginas do site" });
    for (const nome of ["Tecnologia", "Metodologia", "Dojo"]) {
      const link = navegacao.getByRole("link", { name: nome });
      if (nome === nav) {
        await expect(link, caminho).toHaveAttribute("aria-current", "page");
      } else {
        await expect(link, caminho).not.toHaveAttribute("aria-current");
      }
    }
  }

  // Percorre as páginas pela navegação, a partir da inicial.
  await page.goto(`${SITE}/`);
  for (const { caminho, titulo, nav } of PAGINAS_SITE) {
    if (nav === null) {
      continue;
    }
    await page.getByRole("navigation", { name: "Páginas do site" }).getByRole("link", { name: nav }).click();
    await expect(page).toHaveURL(`${SITE}${caminho}`);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(titulo);
  }

  expect(erros).toEqual([]);
});
