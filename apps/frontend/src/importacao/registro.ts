/** Confirmação da pasta e registro dos vídeos dela (F09, plano de 2026-12-28; LG2). */
import { ErroApi, exigir, type Cliente } from "../api/cliente";
import { confirmacaoDaPasta, confirmacaoValida, type LabVideo } from "../laboratorio";
import { procurarRegistrados, type Lido } from "./pasta";

const LAB = "/api/v1/admin/laboratorio";

export interface Confirmacao {
  fonteId: string;
  licencaId: string;
}

async function fonteDaPasta(cliente: Cliente, nome: string): Promise<string | undefined> {
  const fontes = await exigir(cliente.GET(`${LAB}/fontes`));
  return fontes.find((f) => f.tipo === "propria" && f.nome === nome)?.id;
}

const daFonte = (fonteId: string) => ({ params: { path: { fonte_id: fonteId } } });

/** A confirmação em vigor da pasta com este nome, ou `null` se ela ainda não foi confirmada. */
export async function confirmacaoDe(cliente: Cliente, nome: string): Promise<Confirmacao | null> {
  const fonteId = await fonteDaPasta(cliente, nome);
  if (fonteId === undefined) {
    return null;
  }
  const licencas = await exigir(cliente.GET(`${LAB}/fontes/{fonte_id}/licencas`, daFonte(fonteId)));
  const valida = confirmacaoValida(licencas);
  return valida === undefined ? null : { fonteId, licencaId: valida.id };
}

/** Registra a confirmação. Se a anterior tinha sido retirada, os vídeos já registrados passam a usar esta. */
export async function confirmarPasta(cliente: Cliente, nome: string): Promise<Confirmacao> {
  const fonteId =
    (await fonteDaPasta(cliente, nome)) ??
    (await exigir(cliente.POST(`${LAB}/fontes`, { body: { tipo: "propria", nome, endereco: null } }))).id;
  const licenca = await exigir(
    cliente.POST(`${LAB}/fontes/{fonte_id}/licencas`, { ...daFonte(fonteId), body: confirmacaoDaPasta() }),
  );
  await exigir(cliente.POST(`${LAB}/licencas/{licenca_id}/aplicar`, { params: { path: { licenca_id: licenca.id } } }));
  return { fonteId, licencaId: licenca.id };
}

/** Registra os vídeos novos, um por vez. Para na primeira falha que não seja um vídeo já registrado. */
export async function registrarVideos(
  cliente: Cliente,
  { fonteId, licencaId }: Confirmacao,
  novos: readonly Lido[],
  aoAndar: (feitos: number) => void,
): Promise<Map<string, LabVideo>> {
  const registrados = new Map<string, LabVideo>();
  for (const [feitos, { arquivo, sha256 }] of novos.entries()) {
    aoAndar(feitos);
    try {
      const video = await exigir(
        cliente.POST(`${LAB}/videos`, {
          body: {
            fonte_id: fonteId,
            licenca_id: licencaId,
            sha256,
            tamanho_bytes: arquivo.size,
            youtube_id: null,
            finalidade: "treino",
          },
        }),
      );
      registrados.set(sha256, video);
    } catch (erro) {
      if (!(erro instanceof ErroApi) || erro.codigo !== "video-repetido") {
        throw erro;
      }
      // Outra aba registrou no meio do caminho.
      for (const [hash, video] of await procurarRegistrados(cliente, [sha256])) {
        registrados.set(hash, video);
      }
    }
  }
  return registrados;
}
