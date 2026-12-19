// Confere o build do sistema (F07-03, #138): CSP, noindex e Referrer-Policy na página, robots.txt fechado, nenhum
// script inline e config.json presente. Roda depois do `vite build`.
// Desde a F07-05a (#147, decisão D3 da F04): nenhum modelo de pose no build e nenhum bloco `modelo` no config.json.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import process from "node:process";

const falhas = [];
const conferir = (condicao, mensagem) => {
  if (!condicao) falhas.push(mensagem);
};

// O Vite escreve as aspas dos atributos como entidades (&#39;); o navegador as decodifica.
const decodificar = (html) => html.replaceAll("&#39;", "'").replaceAll("&quot;", '"').replaceAll("&amp;", "&");
const pagina = decodificar(readFileSync("dist/index.html", "utf8"));
const robots = readFileSync("dist/robots.txt", "utf8");

conferir(
  /<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self';/.test(pagina),
  "index.html sem CSP",
);
conferir(/<meta name="robots" content="noindex, nofollow"/.test(pagina), "index.html sem noindex");
conferir(/<meta name="referrer" content="no-referrer"/.test(pagina), "index.html sem no-referrer");
conferir(/Disallow: \//.test(robots), "robots.txt não fecha o sistema");
conferir(existsSync("dist/config.json"), "falta dist/config.json");
conferir(!/<script>(?!<\/script>)/.test(pagina), "há script inline");
const modelos = readdirSync("dist", { recursive: true }).filter((nome) => /\.(onnx|pt)$/i.test(String(nome)));
conferir(modelos.length === 0, `modelo de pose no build: ${modelos.join(", ")}`);
if (existsSync("dist/config.json")) {
  conferir(
    !("modelo" in JSON.parse(readFileSync("dist/config.json", "utf8"))),
    "config.json do build com o bloco modelo",
  );
}

if (falhas.length > 0) {
  process.stderr.write(`conferir-dist: ${falhas.join("; ")}\n`);
  process.exit(1);
}
process.stdout.write("conferir-dist: ok\n");
