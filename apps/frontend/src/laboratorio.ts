/** Laboratório de IA (F09-02b, #278; decisões LD1 a LD7): tipos, ID do YouTube, "não serve" e resumo. */
import type { components } from "./api/esquema";

export type Fonte = components["schemas"]["FonteSaida"];
export type Licenca = components["schemas"]["LicencaSaida"];
export type LabVideo = components["schemas"]["LabVideoSaida"];
export type Manifesto = components["schemas"]["ManifestoSaida"];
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

const ID = /^[A-Za-z0-9_-]{11}$/;
const SITES = new Set(["youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"]);

/** O ID do vídeo a partir do link ou do próprio ID (LD4); `null` se o texto não for nenhum dos dois. */
export function idDoYoutube(texto: string): string | null {
  const limpo = texto.trim();
  if (ID.test(limpo)) {
    return limpo;
  }
  let endereco: URL;
  try {
    endereco = new URL(/^https?:\/\//i.test(limpo) ? limpo : `https://${limpo}`);
  } catch {
    return null;
  }
  const partes = endereco.pathname.split("/").filter(Boolean);
  let id: string | null | undefined = null;
  if (endereco.hostname === "youtu.be") {
    id = partes[0];
  } else if (SITES.has(endereco.hostname)) {
    id = ["shorts", "live", "embed"].includes(partes[0] ?? "") ? partes[1] : endereco.searchParams.get("v");
  }
  return typeof id === "string" && ID.test(id) ? id : null;
}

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
