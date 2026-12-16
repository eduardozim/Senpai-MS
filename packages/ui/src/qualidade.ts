/**
 * Conferências de i18n usadas pelos testes dos apps (F07-02, #136; decisão Z3). Não entra no bundle: só os testes
 * importam `@senpai/ui/qualidade`.
 */
import ts from "typescript";

/** Achata um dicionário em pares "a.b.c" → valor. */
export function chavesPlanas(dicionario: object, prefixo = ""): Map<string, unknown> {
  const saida = new Map<string, unknown>();
  for (const [chave, valor] of Object.entries(dicionario)) {
    const caminho = prefixo === "" ? chave : `${prefixo}.${chave}`;
    if (typeof valor === "object" && valor !== null && !Array.isArray(valor)) {
      for (const [interna, folha] of chavesPlanas(valor as object, caminho)) {
        saida.set(interna, folha);
      }
    } else {
      saida.set(caminho, valor);
    }
  }
  return saida;
}

/**
 * Confere que EN e JA têm exatamente as chaves do PT-BR, que todo valor é texto e que nenhum texto em PT-BR está em
 * branco. EN e JA podem ficar em branco (pendência registrada). Devolve a lista de problemas; vazia, está tudo certo.
 */
export function conferirDicionarios(dicionarios: { "pt-BR": object; en: object; ja: object }): string[] {
  const problemas: string[] = [];
  const base = chavesPlanas(dicionarios["pt-BR"]);
  for (const [chave, valor] of base) {
    if (typeof valor !== "string") {
      problemas.push(`pt-BR: ${chave} não é texto`);
    } else if (valor.trim() === "") {
      problemas.push(`pt-BR: ${chave} está em branco`);
    }
  }
  for (const idioma of ["en", "ja"] as const) {
    const outro = chavesPlanas(dicionarios[idioma]);
    for (const chave of base.keys()) {
      if (!outro.has(chave)) {
        problemas.push(`${idioma}: falta ${chave}`);
      }
    }
    for (const [chave, valor] of outro) {
      if (!base.has(chave)) {
        problemas.push(`${idioma}: ${chave} não existe em pt-BR`);
      } else if (typeof valor !== "string") {
        problemas.push(`${idioma}: ${chave} não é texto`);
      }
    }
  }
  return problemas;
}

/** Atributos que o usuário lê ou ouve e que, por isso, precisam vir do dicionário. */
export const ATRIBUTOS_TRADUZIVEIS = ["aria-label", "title", "alt", "placeholder"] as const;

/**
 * Procura texto escrito direto no JSX: texto entre tags e atributos traduzíveis com valor literal. Devolve
 * "linha: trecho" de cada ocorrência; vazia, o arquivo só usa o dicionário (ou constantes como a marca).
 */
export function textosLiterais(nomeArquivo: string, codigo: string): string[] {
  const fonte = ts.createSourceFile(nomeArquivo, codigo, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const achados: string[] = [];
  const registrar = (no: ts.Node, trecho: string) => {
    const { line } = fonte.getLineAndCharacterOfPosition(no.getStart(fonte));
    achados.push(`${String(line + 1)}: ${trecho}`);
  };
  const visitar = (no: ts.Node) => {
    if (ts.isJsxText(no) && no.getText(fonte).trim() !== "") {
      registrar(no, no.getText(fonte).trim());
    }
    if (ts.isJsxAttribute(no)) {
      const nome = no.name.getText(fonte);
      const valor = no.initializer;
      const literal =
        valor !== undefined &&
        (ts.isStringLiteral(valor) ||
          (ts.isJsxExpression(valor) &&
            valor.expression !== undefined &&
            (ts.isStringLiteral(valor.expression) || ts.isNoSubstitutionTemplateLiteral(valor.expression))));
      if ((ATRIBUTOS_TRADUZIVEIS as readonly string[]).includes(nome) && literal) {
        registrar(no, no.getText(fonte));
      }
    }
    ts.forEachChild(no, visitar);
  };
  visitar(fonte);
  return achados;
}
