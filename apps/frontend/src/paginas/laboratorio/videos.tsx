import { Botao, Estado } from "@senpai/ui";
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { useEnvio } from "../../formulario";
import { cancelarExtracao } from "../../importacao/extrair";
import { CHAVE_LAB, NAO_SERVE, type LabVideo, type NaoServe } from "../../laboratorio";
import { useNumeros } from "../../numeros";
import { useFontes } from "./consultas";

const TAMANHO = 50;
const SELECT = "h-10 rounded-md border border-borda bg-superficie px-3 text-texto";

/** A extração das poses, só com números (LF9): nada aqui é nota do vídeo. */
function Poses({ video }: { video: LabVideo }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const { decimal } = useNumeros();
  const { extracao } = video;
  if (extracao === null) {
    return <p className="text-texto-suave">{t("laboratorio.poses.nenhuma")}</p>;
  }
  const { situacao, recusa, fps, maior_intervalo_ms: intervalo, fim_ms: fim, duracao_ms: duracao } = extracao;
  const minutos = (ms: number) => decimal(ms / 60_000, 1);
  return (
    <div className="flex flex-col gap-1">
      <p>{t(`laboratorio.poses.${situacao}`)}</p>
      {recusa !== null && <p>{t(`laboratorio.recusas.${recusa}`)}</p>}
      {(situacao === "concluida" || situacao === "aberta") && (
        <ul className="list-disc pl-5 text-texto-suave">
          {fps !== null && <li>{t("laboratorio.poses.fps", { fps: decimal(fps, 1) })}</li>}
          {intervalo !== null && (
            <li>{t("laboratorio.poses.intervalo", { segundos: decimal(intervalo / 1000, 2) })}</li>
          )}
          {extracao.quadros > 0 && (
            <li>{t("laboratorio.poses.duas", { n: extracao.quadros_com_duas, total: extracao.quadros })}</li>
          )}
          {fim !== null && (
            <li>
              {duracao === null
                ? t("laboratorio.fila.lido", { tempo: minutos(fim) })
                : t("laboratorio.fila.lido_de", { tempo: minutos(fim), duracao: minutos(duracao) })}
            </li>
          )}
        </ul>
      )}
      {situacao === "aberta" && (
        <div>
          <Confirmar
            rotulo={t("laboratorio.poses.cancelar")}
            titulo={t("laboratorio.poses.cancelar_titulo")}
            texto={t("laboratorio.poses.cancelar_texto")}
            acao={async () => {
              await cancelarExtracao(cliente, extracao.id);
              await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
            }}
          />
        </div>
      )}
    </div>
  );
}

function ItemVideo({
  video,
  pasta,
  arquivo,
}: {
  video: LabVideo;
  pasta: string | undefined;
  arquivo: string | undefined;
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const datas = useDatas();
  const { decimal } = useNumeros();
  const caminho = { params: { path: { video_id: video.id } } };
  const nome = arquivo ?? video.youtube_id ?? video.sha256.slice(0, 12);
  const id = useId();
  const [motivo, setMotivo] = useState<NaoServe>(NAO_SERVE[0]);
  const desfazer = useEnvio();
  return (
    <li className="flex flex-col gap-2 rounded-md border border-borda p-3 text-sm">
      <p className="font-medium wrap-anywhere">{nome}</p>
      <p className="text-texto-suave">
        {t("laboratorio.video.item", {
          finalidade: t(`laboratorio.finalidades.${video.finalidade}`),
          tamanho: decimal(video.tamanho_bytes / 1024 ** 2, 1),
          data: datas.instante(video.criado_em),
          hash: video.sha256.slice(0, 12),
        })}
      </p>
      {pasta !== undefined && (
        <p className="text-texto-suave wrap-anywhere">{t("laboratorio.video.da_pasta", { pasta })}</p>
      )}
      <Poses video={video} />
      {video.pode_treinar ? (
        <p>
          <Estado tipo="sucesso">{t("laboratorio.video.pode")}</Estado>
        </p>
      ) : (
        <div>
          <Estado tipo="atencao">{t("laboratorio.video.nao_pode")}</Estado>
          <ul className="list-disc pl-5">
            {video.motivos.map((motivo) => (
              <li key={motivo}>{t(`laboratorio.motivos.${motivo}`)}</li>
            ))}
          </ul>
        </div>
      )}
      {video.nao_serve !== null && (
        <p>{t("laboratorio.video.nao_serve_motivo", { motivo: t(`laboratorio.nao_serve.${video.nao_serve}`) })}</p>
      )}
      <Alerta>{desfazer.erro}</Alerta>
      {video.retirado_em === null && (
        <div className="flex flex-wrap gap-2">
          {video.motivos.includes("bloqueado-no-legado") && (
            <Confirmar
              rotulo={t("laboratorio.video.liberar")}
              titulo={t("laboratorio.video.liberar_titulo", { video: nome })}
              texto={t("laboratorio.video.liberar_texto")}
              acao={async () => {
                await exigir(cliente.POST("/api/v1/admin/laboratorio/videos/{video_id}/liberar", caminho));
                await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
              }}
            />
          )}
          {video.nao_serve === null ? (
            <Confirmar
              rotulo={t("laboratorio.video.nao_serve")}
              titulo={t("laboratorio.video.nao_serve_titulo", { video: nome })}
              texto={t("laboratorio.video.nao_serve_texto")}
              acao={async () => {
                await exigir(
                  cliente.PUT("/api/v1/admin/laboratorio/videos/{video_id}/nao-serve", {
                    ...caminho,
                    body: { motivo },
                  }),
                );
                await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
              }}
            >
              <div className="flex flex-col gap-1">
                <label htmlFor={`${id}-motivo`} className="text-sm font-medium">
                  {t("laboratorio.video.nao_serve_porque")}
                </label>
                <select
                  id={`${id}-motivo`}
                  value={motivo}
                  onChange={(evento) => {
                    setMotivo(evento.currentTarget.value as NaoServe);
                  }}
                  className={SELECT}
                >
                  {NAO_SERVE.map((opcao) => (
                    <option key={opcao} value={opcao}>
                      {t(`laboratorio.nao_serve.${opcao}`)}
                    </option>
                  ))}
                </select>
              </div>
            </Confirmar>
          ) : (
            <Botao
              type="button"
              variante="contorno"
              tamanho="pequeno"
              disabled={desfazer.enviando}
              onClick={() =>
                void desfazer.executar(async () => {
                  await exigir(cliente.DELETE("/api/v1/admin/laboratorio/videos/{video_id}/nao-serve", caminho));
                  await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
                })
              }
            >
              {t("laboratorio.video.volta_a_servir")}
            </Botao>
          )}
          <Confirmar
            rotulo={t("laboratorio.video.retirar")}
            titulo={t("laboratorio.video.retirar_titulo", { video: nome })}
            texto={t("laboratorio.video.retirar_texto")}
            acao={async () => {
              await exigir(cliente.POST("/api/v1/admin/laboratorio/videos/{video_id}/retirar", caminho));
              await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
            }}
          />
        </div>
      )}
    </li>
  );
}

/**
 * Todos os vídeos, do mais novo para o mais antigo, com a situação calculada pelo servidor. O nome do arquivo só aparece
 * com a pasta aberta nesta visita: ele não vai para o servidor.
 */
export function Videos({ nomes }: { nomes: ReadonlyMap<string, string> }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const id = useId();
  const fontes = useFontes();
  const pastas = new Map((fontes.data ?? []).map((f) => [f.id, f.nome]));
  const videos = useInfiniteQuery({
    queryKey: [...CHAVE_LAB, "videos"],
    initialPageParam: null as { antes: string; antes_id: string } | null,
    queryFn: ({ pageParam, signal }) =>
      exigir(
        cliente.GET("/api/v1/admin/laboratorio/videos", {
          params: { query: { limite: TAMANHO, ...(pageParam ?? {}) } },
          signal,
        }),
      ),
    getNextPageParam: (pagina) => {
      const ultimo = pagina.at(-1);
      return pagina.length < TAMANHO || ultimo === undefined ? null : { antes: ultimo.criado_em, antes_id: ultimo.id };
    },
  });
  return (
    <section aria-labelledby={id} className="flex flex-col gap-4">
      <h2 id={id} className="text-lg font-bold">
        {t("laboratorio.video.titulo")}
      </h2>
      {videos.isPending ? (
        <Carregando />
      ) : videos.isError ? (
        <FalhaAoCarregar erro={videos.error} tentar={() => void videos.refetch()} />
      ) : videos.data.pages.flat().length === 0 ? (
        <p className="text-sm text-texto-suave">{t("laboratorio.video.vazio")}</p>
      ) : (
        <>
          <ul className="flex flex-col gap-2">
            {videos.data.pages.flat().map((video) => (
              <ItemVideo
                key={video.id}
                video={video}
                pasta={pastas.get(video.fonte_id)}
                arquivo={nomes.get(video.id)}
              />
            ))}
          </ul>
          {videos.hasNextPage && (
            <div>
              <Botao
                type="button"
                variante="contorno"
                disabled={videos.isFetchingNextPage}
                onClick={() => void videos.fetchNextPage()}
              >
                {t("laboratorio.video.mais")}
              </Botao>
            </div>
          )}
        </>
      )}
    </section>
  );
}
