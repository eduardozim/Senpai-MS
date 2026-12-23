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

/**
 * A última leitura de token, para o diagnóstico da #200: nome do arquivo, tamanhos e quantos arquivos novos havia.
 * Nunca guarda o token, o texto nem o endereço.
 */
let ultima = null;

/** Mensagem de falha de uma chamada: o `codigo` da resposta e a última leitura de e-mail (#200). */
export async function descreverFalha(resposta, caminho, esperado) {
  if (resposta.status === esperado) {
    return caminho;
  }
  let codigo;
  try {
    codigo = (await resposta.clone().json()).codigo ?? "sem codigo";
  } catch {
    codigo = "corpo sem JSON";
  }
  const leitura =
    ultima === null
      ? "nenhum e-mail lido"
      : `último e-mail lido: ${ultima.arquivo} (${String(ultima.bytes)} bytes, token com ${String(ultima.token)} ` +
        `caracteres, ${String(ultima.novos)} arquivo(s) novo(s) na pasta)`;
  return `${caminho}: ${String(resposta.status)} ${codigo}; ${leitura}`;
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
        if (achado) {
          ultima = { arquivo: nome, bytes: texto.length, token: achado[1].length, novos: novos.length };
          return achado[1];
        }
      }
    }
    await esperar(200);
  }
  throw new Error(`e2e: o e-mail com ${caminho} não chegou à pasta`);
}
