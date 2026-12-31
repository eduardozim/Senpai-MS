/**
 * Onde a cor das fitas contraria os nomes Aka e Shiro (LR3 a LR7, #320). Só opina com os dois lutadores à vista: com um
 * só, a medição de 2026-12-31 teve alarmes falsos tão fortes quanto os certos. Os limites saíram de dois vídeos.
 */
import type { QuadrosDoVideo, Trecho } from "../laboratorio";
import type { Cor } from "./cor";

export type QuadroDoVideo = QuadrosDoVideo["quadros"][number] & { pedaco: number; posicao: number };
export interface Leitura {
  ms: number;
  /** A cor nas costas de quem está com o nome de Aka e com o de Shiro. */
  cores: readonly [Cor, Cor];
}
export interface Troca {
  de: number;
  ate: number;
  /** O quadro em que a troca começou, para a marca nova. */
  quadro: QuadroDoVideo;
}

const JANELA_MS = 2000;
const PASSO_MS = 500;
const LEITURAS_NA_JANELA = 5;
const LIMITE = -0.4;
/** Uma leitura sozinha só diz de que lado está a fita quando é clara. */
const CLARA = 0.5;
/** A parte das costas a partir da qual mais fita não muda a opinião. */
const VERMELHO_CHEIO = 0.04;
const BRANCO_CHEIO = 0.08;

/** De -2 (as fitas dizem que os nomes estão trocados) a 2 (dizem que estão certos); perto de 0, sem opinião. */
export function nota([aka, shiro]: Leitura["cores"]): number {
  const parte = (valor: number, cheio: number) => Math.min(valor, cheio) / cheio;
  return (
    parte(aka.vermelho, VERMELHO_CHEIO) -
    parte(shiro.vermelho, VERMELHO_CHEIO) +
    parte(shiro.branco, BRANCO_CHEIO) -
    parte(aka.branco, BRANCO_CHEIO)
  );
}

/** Os dois à vista e sem se encostar: ali, um não vira o outro. */
function separados({ pessoas, lutadores: [aka, shiro] }: QuadroDoVideo): boolean {
  const a = pessoas.at(aka ?? pessoas.length);
  const b = pessoas.at(shiro ?? pessoas.length);
  if (a === undefined || b === undefined) {
    return false;
  }
  const [a1 = 0, , a2 = 0] = a;
  const [b1 = 0, , b2 = 0] = b;
  return a2 < b1 || b2 < a1;
}

function noTrecho(trecho: Trecho, leituras: readonly Leitura[], quadros: readonly QuadroDoVideo[]): Troca[] {
  const notas = leituras
    .filter(({ ms }) => ms >= trecho.ms && ms <= trecho.ate_ms)
    .map(({ ms, cores }) => ({ ms, nota: nota(cores) }));
  const alarmes: number[] = [];
  for (let de = trecho.ms; de + JANELA_MS <= trecho.ate_ms; de += PASSO_MS) {
    const janela = notas.filter(({ ms }) => ms >= de && ms < de + JANELA_MS);
    const soma = janela.reduce((total, n) => total + n.nota, 0);
    if (janela.length >= LEITURAS_NA_JANELA && soma / janela.length < LIMITE) {
      alarmes.push(de);
    }
  }
  const grupos: { de: number; ate: number }[] = [];
  for (const de of alarmes) {
    const grupo = grupos.at(-1);
    if (grupo !== undefined && de <= grupo.ate) {
      grupo.ate = de + JANELA_MS;
    } else {
      grupos.push({ de, ate: de + JANELA_MS });
    }
  }
  const trocas = grupos.flatMap(({ de, ate }) => {
    const doGrupo = notas.filter(({ ms }) => ms >= de && ms < ate);
    // Onde as fitas deixam de combinar: o ponto com a maior soma das notas de antes. Uma leitura errada não o muda.
    let soma = 0;
    let maior = 0;
    let inicio = doGrupo.at(0)?.ms ?? de;
    doGrupo.forEach((n, i) => {
      soma += n.nota;
      if (soma >= maior) {
        maior = soma;
        inicio = doGrupo.at(i + 1)?.ms ?? inicio;
      }
    });
    const certa = notas.filter((n) => n.ms < inicio && n.nota >= CLARA).at(-1)?.ms ?? -1;
    let k = quadros.filter(({ ms }) => ms <= inicio + 0.5).length - 1;
    // Daí para trás, enquanto os dois estão separados: a troca foi antes.
    for (let antes = quadros.at(k - 1); k > 0 && antes !== undefined; antes = quadros.at(k - 1)) {
      if (antes.ms < trecho.ms - 0.5 || antes.ms <= certa || !separados(antes)) {
        break;
      }
      k -= 1;
    }
    const quadro = quadros.at(Math.max(k, 0));
    return quadro === undefined ? [] : [{ de: quadro.ms, ate, quadro }];
  });
  // A pessoa já disse que ali está certo (LR5).
  return trocas.filter(({ de }) => !(trecho.conferido && Math.abs(de - trecho.ms) < 1));
}

export const acharTrocas = (
  trechos: readonly Trecho[],
  leituras: readonly Leitura[],
  quadros: readonly QuadroDoVideo[],
): Troca[] => trechos.filter(({ lados }) => lados === "fita").flatMap((trecho) => noTrecho(trecho, leituras, quadros));
