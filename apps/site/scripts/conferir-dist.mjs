// Confere o build do site (F07-02, #136; decisões Z4 e Z7; páginas do handoff v2.1, #184): CSP em todas as páginas,
// noindex só na subpágina, robots.txt sem ambientes e nenhum sitemap. Roda depois do `vite build`.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import process from "node:process";

const falhas = [];
const conferir = (condicao, mensagem) => {
  if (!condicao) falhas.push(mensagem);
};

// O Vite escreve as aspas dos atributos como entidades (&#39;); o navegador as decodifica.
const decodificar = (html) => html.replaceAll("&#39;", "'").replaceAll("&quot;", '"').replaceAll("&amp;", "&");
const inicio = decodificar(readFileSync("dist/index.html", "utf8"));
const publicas = ["recursos", "tecnologia", "metodologia", "dojo", "perguntas"].map((nome) => ({
  nome,
  html: existsSync(`dist/${nome}/index.html`) ? decodificar(readFileSync(`dist/${nome}/index.html`, "utf8")) : "",
}));
const ambientes = decodificar(readFileSync("dist/ambientes/index.html", "utf8"));
const robots = readFileSync("dist/robots.txt", "utf8");
const csp = /<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self';/;

conferir(csp.test(inicio), "dist/index.html sem CSP");
conferir(csp.test(ambientes), "dist/ambientes/index.html sem CSP");
for (const { nome, html } of publicas) {
  conferir(html !== "", `falta dist/${nome}/index.html`);
  conferir(csp.test(html), `dist/${nome}/index.html sem CSP`);
  conferir(!/noindex/.test(html), `${nome} com noindex`);
  conferir(!/ambientes/.test(html), `${nome} cita ambientes`);
}
conferir(/<meta name="robots" content="noindex, nofollow"/.test(ambientes), "subpágina sem noindex");
conferir(!/noindex/.test(inicio), "homepage com noindex");
conferir(!/ambientes/.test(inicio), "homepage cita ambientes");
conferir(!/ambientes/i.test(robots), "robots.txt cita ambientes");
conferir(!readdirSync("dist").some((nome) => /sitemap/i.test(nome)), "há sitemap no dist");
conferir(existsSync("dist/config.json"), "falta dist/config.json");
conferir(
  !/<script>(?!<\/script>)/.test([inicio, ambientes, ...publicas.map(({ html }) => html)].join("")),
  "há script inline",
);

if (falhas.length > 0) {
  process.stderr.write(`conferir-dist: ${falhas.join("; ")}\n`);
  process.exit(1);
}
process.stdout.write("conferir-dist: ok\n");
