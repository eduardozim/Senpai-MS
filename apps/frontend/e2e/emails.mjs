// Leitura dos e-mails gravados pela API em arquivo (F07-03, #138): devolve o token do link do e-mail mais novo para um
// destinatário, desfazendo as quebras do quoted-printable. Usado pelo preparo e pelos testes das telas públicas.
import { readdir, readFile } from "node:fs/promises";
import { join } from "node:path";
import process from "node:process";
import { setTimeout as esperar } from "node:timers/promises";

/** A pasta dos e-mails da API vista do Windows (SENPAI_E2E_EMAILS). */
export function pastaDosEmails() {
  const pasta = process.env.SENPAI_E2E_EMAILS;
  if (!pasta) {
    throw new Error("e2e: defina SENPAI_E2E_EMAILS (a pasta dos e-mails da API; veja docs/SETUP.md)");
  }
  return pasta;
}

/** Os nomes dos arquivos já presentes, para ignorar e-mails antigos. */
export async function emailsAtuais(pasta) {
  return new Set(await readdir(pasta));
}

/** O caminho e o token do link no e-mail mais novo para `para` que contenha `caminho`. */
export async function tokenDoEmail(pasta, para, antes, caminho) {
  for (let tentativa = 0; tentativa < 100; tentativa += 1) {
    const novos = (await readdir(pasta))
      .filter((nome) => nome.endsWith(".eml") && !antes.has(nome))
      .sort()
      .reverse();
    for (const nome of novos) {
      const texto = (await readFile(join(pasta, nome), "utf8")).replace(/=\r?\n/g, "").replaceAll("=3D", "=");
      if (texto.includes(para)) {
        const achado = new RegExp(`${caminho}\\?token=([A-Za-z0-9_-]+)`).exec(texto);
        if (achado) return achado[1];
      }
    }
    await esperar(200);
  }
  throw new Error(`e2e: o e-mail com ${caminho} não chegou à pasta`);
}
