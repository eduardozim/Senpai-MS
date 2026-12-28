import { Botao, Estado } from "@senpai/ui";
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta, Campo } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { campo, useEnvio } from "../../formulario";
import { sha256EmPartes } from "../../importacao/hash";
import { CHAVE_LAB, idDoYoutube, NAO_SERVE, type Fonte, type LabVideo, type NaoServe } from "../../laboratorio";
import { useNumeros } from "../../numeros";
import { useLicencas } from "./consultas";
import { LicencaEFinalidade, SELECT } from "./opcoes";

const TAMANHO = 50;

/** Registra um vídeo por vez (LD2): o hash é calculado aqui, e o arquivo não sai do computador. */
function RegistrarVideo({ fonte }: { fonte: Fonte }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const id = useId();
  const licencas = useLicencas(fonte.id);
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [falha, setFalha] = useState<string | null>(null);
  const [registrado, setRegistrado] = useState(false);
  const { erro, enviando, enviar } = useEnvio();

  const registrar = async (dados: FormData, formulario: HTMLFormElement) => {
    setFalha(null);
    setRegistrado(false);
    if (arquivo === null || arquivo.size === 0) {
      setFalha(t("laboratorio.video.arquivo_vazio"));
      return;
    }
    const youtubeId = fonte.tipo === "youtube" ? idDoYoutube(campo(dados, "youtube")) : null;
    if (fonte.tipo === "youtube" && youtubeId === null) {
      setFalha(t("laboratorio.video.link_invalido"));
      return;
    }
    let sha256: string;
    try {
      sha256 = await sha256EmPartes(arquivo);
    } catch {
      setFalha(t("laboratorio.video.arquivo_ilegivel"));
      return;
    }
    await exigir(
      cliente.POST("/api/v1/admin/laboratorio/videos", {
        body: {
          fonte_id: fonte.id,
          licenca_id: campo(dados, "licenca") || null,
          sha256,
          tamanho_bytes: arquivo.size,
          youtube_id: youtubeId,
          finalidade: campo(dados, "finalidade") as LabVideo["finalidade"],
        },
      }),
    );
    formulario.reset();
    setArquivo(null);
    setRegistrado(true);
    await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
  };

  return (
    <form
      aria-labelledby={`${id}-titulo`}
      className="flex max-w-md flex-col gap-3"
      onSubmit={(evento) => {
        const formulario = evento.currentTarget;
        enviar((dados) => registrar(dados, formulario))(evento);
      }}
    >
      <h3 id={`${id}-titulo`} className="font-bold">
        {t("laboratorio.video.registrar_titulo")}
      </h3>
      <p className="text-sm text-texto-suave">{t("laboratorio.video.registrar_texto")}</p>
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-arquivo`} className="text-sm font-medium">
          {t("laboratorio.video.arquivo")}
        </label>
        <input
          id={`${id}-arquivo`}
          type="file"
          accept="video/*,.mkv"
          onChange={(evento) => {
            setArquivo(evento.currentTarget.files?.[0] ?? null);
          }}
        />
      </div>
      {fonte.tipo === "youtube" && (
        <Campo rotulo={t("laboratorio.video.youtube")} name="youtube" required maxLength={300} />
      )}
      <LicencaEFinalidade licencas={licencas.data ?? []} />
      <Alerta>{falha ?? erro}</Alerta>
      {enviando ? (
        <p role="status" className="text-sm">
          <Estado tipo="processamento">{t("laboratorio.video.calculando")}</Estado>
        </p>
      ) : (
        registrado && (
          <p role="status" className="text-sm">
            {t("laboratorio.video.registrado")}
          </p>
        )
      )}
      <div>
        <Botao type="submit" disabled={enviando}>
          {t("laboratorio.video.registrar")}
        </Botao>
      </div>
    </form>
  );
}

function ItemVideo({ video, licenca }: { video: LabVideo; licenca: string | undefined }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const datas = useDatas();
  const { decimal } = useNumeros();
  const caminho = { params: { path: { video_id: video.id } } };
  const nome = video.youtube_id ?? video.sha256.slice(0, 12);
  const id = useId();
  const [motivo, setMotivo] = useState<NaoServe>(NAO_SERVE[0]);
  const desfazer = useEnvio();
  return (
    <li className="flex flex-col gap-2 rounded-md border border-borda p-3 text-sm">
      <p className="font-medium">{nome}</p>
      <p className="text-texto-suave">
        {t("laboratorio.video.item", {
          finalidade: t(`laboratorio.finalidades.${video.finalidade}`),
          tamanho: decimal(video.tamanho_bytes / 1024 ** 2, 1),
          data: datas.instante(video.criado_em),
          hash: video.sha256.slice(0, 12),
        })}
      </p>
      {licenca !== undefined && (
        <p className="text-texto-suave">{t("laboratorio.video.usa_licenca", { referencia: licenca })}</p>
      )}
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

/** Vídeos da fonte, do mais novo para o mais antigo, com a situação calculada pelo servidor. */
export function Videos({ fonte }: { fonte: Fonte }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const id = useId();
  const licencas = useLicencas(fonte.id);
  const referencias = new Map((licencas.data ?? []).map((l) => [l.id, l.referencia]));
  const videos = useInfiniteQuery({
    queryKey: [...CHAVE_LAB, "videos", fonte.id],
    initialPageParam: null as { antes: string; antes_id: string } | null,
    queryFn: ({ pageParam, signal }) =>
      exigir(
        cliente.GET("/api/v1/admin/laboratorio/videos", {
          params: { query: { fonte_id: fonte.id, limite: TAMANHO, ...(pageParam ?? {}) } },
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
              <ItemVideo key={video.id} video={video} licenca={referencias.get(video.licenca_id ?? "")} />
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
      <RegistrarVideo fonte={fonte} />
    </section>
  );
}
