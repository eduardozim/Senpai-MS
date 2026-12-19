// Administrador demo do E2E (F07-04b, #141; decisão BB12): concede o papel pela linha de comando do backend, como
// manda o docs/SETUP.md (seção 11), no banco local. Requer no ambiente do terminal SENPAI_E2E_PYTHON (o Python do
// .venv-baseline) e SENPAI_DATABASE_URL (a URL do dono do banco local). Nada é gravado em arquivo.
import { execFile } from "node:child_process";
import process from "node:process";
import { promisify } from "node:util";

const executar = promisify(execFile);

/** Motivo para pular o teste, ou null se o ambiente permite conceder o papel. */
export function semAdministrador() {
  if (!process.env.SENPAI_E2E_PYTHON || !process.env.SENPAI_DATABASE_URL) {
    return "defina SENPAI_E2E_PYTHON e SENPAI_DATABASE_URL (dono do banco local; veja docs/SETUP.md, seção 16)";
  }
  return null;
}

export async function tornarAdministrador(email) {
  await executar(process.env.SENPAI_E2E_PYTHON, ["-m", "senpai_backend", "admin", "conceder", "--email", email], {
    env: process.env,
    timeout: 60_000,
  });
}
