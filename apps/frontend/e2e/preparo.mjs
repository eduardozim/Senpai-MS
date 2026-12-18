// Preparo do E2E (F07-03, #138): cria uma conta demo-f07-* pela API, confirma o e-mail pelo .eml e entrega e-mail e
// senha aos testes pelo ambiente. Cada execução cria uma conta nova (limite de 10 cadastros por IP a cada 15 min).
// Requer SENPAI_E2E_EMAILS: a pasta dos e-mails da API vista do Windows (SENPAI_EMAIL_DIR do Compose).
import { randomBytes } from "node:crypto";
import { readdir, readFile } from "node:fs/promises";
import { join } from "node:path";
import process from "node:process";
import { setTimeout as esperar } from "node:timers/promises";

const SISTEMA = "http://localhost:5173";

async function chamar(caminho, corpo, esperado) {
  const resposta = await globalThis.fetch(`${SISTEMA}/api/v1${caminho}`, {
    method: "POST",
    headers: { "content-type": "application/json", origin: SISTEMA },
    body: JSON.stringify(corpo),
  });
  if (resposta.status !== esperado) {
    throw new Error(`preparo: ${caminho} respondeu ${resposta.status}, esperado ${esperado}`);
  }
}

/** O token do link no e-mail mais novo para `para`, desfazendo as quebras do quoted-printable. */
async function token(pasta, para, antes) {
  for (let tentativa = 0; tentativa < 100; tentativa += 1) {
    const novos = (await readdir(pasta))
      .filter((nome) => nome.endsWith(".eml") && !antes.has(nome))
      .sort()
      .reverse();
    for (const nome of novos) {
      const texto = (await readFile(join(pasta, nome), "utf8")).replace(/=\r?\n/g, "").replaceAll("=3D", "=");
      if (texto.includes(para)) {
        const achado = /token=([A-Za-z0-9_-]+)/.exec(texto);
        if (achado) return achado[1];
      }
    }
    await esperar(200);
  }
  throw new Error("preparo: o e-mail de confirmação não chegou à pasta");
}

export default async function preparo() {
  const pasta = process.env.SENPAI_E2E_EMAILS;
  if (!pasta) {
    throw new Error("preparo: defina SENPAI_E2E_EMAILS (a pasta dos e-mails da API; veja docs/SETUP.md)");
  }
  const sufixo = `${Date.now().toString(36)}-${randomBytes(3).toString("hex")}`;
  const email = `demo-f07-e2e-${sufixo}@example.invalid`;
  const senha = randomBytes(18).toString("base64url");
  const antes = new Set(await readdir(pasta));
  await chamar("/auth/cadastro", { email, nome: "Demo F07 E2E", senha, data_nascimento: "1990-01-01" }, 202);
  await chamar("/auth/email/confirmar", { token: await token(pasta, email, antes) }, 200);
  process.env.SENPAI_E2E_EMAIL = email;
  process.env.SENPAI_E2E_SENHA = senha;
}
