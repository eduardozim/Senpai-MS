/** Laboratório de IA (F09-02b, #278; F09-03b, #299): tipos, "não serve", resumo e a confirmação da pasta. */
import type { components } from "./api/esquema";

export type Fonte = components["schemas"]["FonteSaida"];
export type Licenca = components["schemas"]["LicencaSaida"];
export type LabVideo = components["schemas"]["LabVideoSaida"];
export type LabExtracao = components["schemas"]["LabExtracaoSaida"];
export type Manifesto = components["schemas"]["ManifestoSaida"];
export type Canal = components["schemas"]["CanalSaida"];
export type Busca = components["schemas"]["BuscaSaida"];
export type Ajustes = components["schemas"]["AjustesDados"];
type AcompanhamentoSaida = components["schemas"]["AcompanhamentoSaida"];
type QuadrosSaida = components["schemas"]["QuadrosSaida"];
// O cliente da API devolve os pares e as caixas como listas simples.
export type Trecho = Omit<components["schemas"]["TrechoSaida"], "lutadores" | "perdidos" | "cobertos"> & {
  lutadores: (number | null)[];
  perdidos: boolean[];
  cobertos: boolean[];
};
export type Acompanhamento = Omit<AcompanhamentoSaida, "perdidos" | "trechos"> & {
  perdidos: boolean[];
  trechos: Trecho[];
};
export type QuadrosDoVideo = Omit<QuadrosSaida, "quadros"> & {
  quadros: {
    ms: number;
    pessoas: number[][];
    lutadores: (number | null)[];
    duvida: boolean[];
    /** As costas de cada lutador, onde fica a fita. */
    troncos: (number[] | null)[];
  }[];
};
export type MarcasDoVideo = components["schemas"]["MarcasSaida"];
export type Marca = components["schemas"]["MarcaSaida"];
export type Lutador = Marca["lutador"];
export type NovoGolpe = components["schemas"]["MarcaDados"];
export type Lance = components["schemas"]["LanceSaida"];
export type RespostaDoLance = Pick<components["schemas"]["LanceDados"], "sugestoes" | "golpes">;
export type FilaDeCuradoria = components["schemas"]["FilaSaida"];
export type Coletor = components["schemas"]["ColetorSaida"];
export type Motivo = LabVideo["motivos"][number];

/** Prefixo das consultas: invalidá-lo atualiza o resumo, as fontes, as licenças e os vídeos. */
export const CHAVE_LAB = ["laboratorio"] as const;

export type NaoServe = NonNullable<LabVideo["nao_serve"]>;

/** Por que um vídeo não serve (LE8), na ordem da tela. */
export const NAO_SERVE: readonly NaoServe[] = [
  "cortes",
  "camera-lenta",
  "camera-em-movimento",
  "fora-do-quadro",
  "outro",
];

/** O dia de hoje em São Paulo (AAAA-MM-DD), o mesmo fuso em que o servidor confere a validade da licença. */
export function hojeEmSaoPaulo(agora = new Date()): string {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "America/Sao_Paulo" }).format(agora);
}

/** Quantos vídeos podem treinar e quantos cada motivo bloqueia; um vídeo pode ter mais de um motivo. */
export function resumir(manifesto: Manifesto): { total: number; podem: number; motivos: [Motivo, number][] } {
  const contagem = new Map<Motivo, number>();
  for (const motivo of manifesto.videos.flatMap((v) => v.motivos)) {
    contagem.set(motivo, (contagem.get(motivo) ?? 0) + 1);
  }
  return {
    total: manifesto.videos.length,
    podem: manifesto.videos.filter((v) => v.pode_treinar).length,
    motivos: [...contagem].sort((a, b) => b[1] - a[1]),
  };
}

/** Instante do vídeo em minutos e segundos (1:05). */
export function relogio(ms: number): string {
  const segundos = Math.floor(ms / 1000);
  return `${String(Math.floor(segundos / 60))}:${String(segundos % 60).padStart(2, "0")}`;
}

/** Só no computador do desenvolvimento: o servidor que tem o modelo de análise (LN9). */
export const ENDERECO_COM_MODELO = "http://localhost:5173/admin/laboratorio";

/** O que a pessoa garante sobre os vídeos de uma pasta ou de um canal. */
export const GARANTIAS = ["permite_treino", "permite_comercial", "sem_menores", "filmados_autorizaram"] as const;

/** O coletor se apresenta a cada 10 segundos; um minuto sem notícia quer dizer desligado (LM5). */
export function coletorLigado({ usada_em }: Coletor, consultadoEm: number): boolean {
  return usada_em !== null && consultadoEm - Date.parse(usada_em) <= 60_000;
}

/** O endereço do canal no YouTube: pelo ID ou, enquanto ele não for identificado, pelo apelido. */
export function enderecoDoCanal({ youtube_id, apelido }: Pick<Canal, "youtube_id" | "apelido">): string {
  const caminho =
    youtube_id === null
      ? `@${encodeURIComponent((apelido ?? "").replace(/^@/, ""))}`
      : `channel/${encodeURIComponent(youtube_id)}`;
  return `https://www.youtube.com/${caminho}`;
}

/** Onde está a prova da permissão, no registro que a confirmação da pasta cria. */
const CONFIRMADA_NA_TELA = "Confirmação feita na tela de treinamento";

/** A confirmação única da pasta (LG2): as quatro garantias juntas, a partir de hoje e sem prazo. */
export const confirmacaoDaPasta = () => ({
  permite_treino: true,
  permite_comercial: true,
  sem_menores: true,
  filmados_autorizaram: true,
  vale_de: hojeEmSaoPaulo(),
  vale_ate: null,
  referencia: CONFIRMADA_NA_TELA,
});

/** A confirmação que vale hoje, se houver. O servidor confere de novo a cada pedaço. */
export function confirmacaoValida(licencas: readonly Licenca[], hoje = hojeEmSaoPaulo()): Licenca | undefined {
  return licencas
    .filter(
      (l) =>
        l.retirada_em === null &&
        l.vale_de <= hoje &&
        (l.vale_ate === null || hoje <= l.vale_ate) &&
        l.permite_treino &&
        l.permite_comercial &&
        l.sem_menores &&
        l.filmados_autorizaram,
    )
    .at(-1);
}

/** Terminado, com os golpes sugeridos e os lados ditos: entra na Fila de Curadoria (LS10, #322). */
export const paraRevisar = (acompanhamento: Acompanhamento): boolean =>
  acompanhamento.situacao === "concluido" &&
  acompanhamento.sugestoes_em !== null &&
  semLado(acompanhamento).length === 0;

/** As marcas de antes da #312, que ainda não dizem quem é o Aka (LP5). */
export const semLado = (acompanhamento: Acompanhamento): Trecho[] =>
  acompanhamento.trechos.filter(({ lados, lutadores }) => lados === null && lutadores.some((l) => l !== null));
