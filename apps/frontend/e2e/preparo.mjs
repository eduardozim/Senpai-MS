// Preparo do E2E (F07-03, #138): cria uma conta demo-f07-* pela API, confirma o e-mail pelo .eml e entrega e-mail e
// senha aos testes pelo ambiente. Cada execução cria uma conta nova aqui e outra em publicas.spec.ts (limite de 10
// cadastros por IP a cada 15 min). Requer SENPAI_E2E_EMAILS: a pasta dos e-mails da API vista do Windows.
// MFA-1 (ADR 0010): os testes seguem o MFA obrigatório; com SENPAI_MFA_OBRIGATORIO=0 na API, o preparo para aqui.
import { randomBytes } from "node:crypto";
import process from "node:process";

import { descreverFalha, emailsAtuais, pastaDosEmails, tokenDoEmail } from "./emails.mjs";

const SISTEMA = "http://localhost:5173";

async function chamar(caminho, corpo, esperado) {
  const resposta = await globalThis.fetch(`${SISTEMA}/api/v1${caminho}`, {
    method: "POST",
    headers: { "content-type": "application/json", origin: SISTEMA },
    body: JSON.stringify(corpo),
  });
  if (resposta.status !== esperado) {
    throw new Error(`preparo: ${await descreverFalha(resposta, caminho, esperado)}, esperado ${esperado}`);
  }
  return resposta;
}

export default async function preparo() {
  const pasta = pastaDosEmails();
  const sufixo = `${Date.now().toString(36)}-${randomBytes(3).toString("hex")}`;
  const email = `demo-f07-e2e-${sufixo}@example.invalid`;
  const senha = randomBytes(18).toString("base64url");
  const antes = await emailsAtuais(pasta);
  await chamar("/auth/cadastro", { email, nome: "Demo F07 E2E", senha, data_nascimento: "1990-01-01" }, 202);
  await chamar("/auth/email/confirmar", { token: await tokenDoEmail(pasta, email, antes, "/confirmar-email") }, 200);
  const { etapa } = await (await chamar("/auth/login", { email, senha }, 200)).json();
  if (etapa !== "configurar_mfa") {
    throw new Error("preparo: a API está com o MFA opcional (SENPAI_MFA_OBRIGATORIO=0); suba-a sem a variável");
  }
  process.env.SENPAI_E2E_EMAIL = email;
  process.env.SENPAI_E2E_SENHA = senha;
}
