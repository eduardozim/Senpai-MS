import { Botao } from "@senpai/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { ehTipoDeVideo, enviarVideo } from "../../analise/envio";
import { fonteDoVideo } from "../../analise/fonte-video";
import { medirVideo } from "../../analise/medir-video";
import { Cancelado } from "../../analise/processar";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { mensagemErro } from "../../erros";
import { useNumeros } from "../../numeros";

/** Até 4 vídeos lado a lado (decisão EE11); a sincronização fica para a F08. */
export const MAX_VIDEOS = 4;

export const chaveSessao = (dojoId: string, sessaoId: string) => ["sessao", dojoId, sessaoId] as const;

/** Um vídeo da sessão, pela URL temporária; renova uma vez quando o vídeo falha (a URL vale 5 minutos). */
function VideoDaSessao({ dojoId, videoId, numero }: { dojoId: string; videoId: string; numero: number }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const [renovado, setRenovado] = useState(false);
  const [falhou, setFalhou] = useState(false);
  const url = useQuery({
    queryKey: ["video-url", dojoId, videoId],
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/videos/{video_id}/url", {
          params: { path: { dojo_id: dojoId, video_id: videoId } },
          signal,
        }),
      ),
    staleTime: 0,
    gcTime: 0,
  });
  return (
    <figure className="flex flex-col gap-1">
      {url.isError ? (
        <p role="alert">{mensagemErro(t, url.error)}</p>
      ) : url.data === undefined ? (
        <Carregando />
      ) : (
        <video
          key={url.data.url}
          src={url.data.url}
          controls
          playsInline
          muted
          preload="metadata"
          className="w-full rounded-md border border-borda bg-video"
          aria-label={t("resultado.grade.video", { n: numero })}
          onError={() => {
            if (renovado) {
              setFalhou(true);
            } else {
              setRenovado(true);
              void url.refetch();
            }
          }}
        />
      )}
      {falhou && <p role="alert">{t("resultado.fonte.video_falhou")}</p>}
      <figcaption className="text-xs text-texto-suave">{t("resultado.grade.video", { n: numero })}</figcaption>
    </figure>
  );
}

type Etapa =
  | { fase: "escolher" }
  | { fase: "medindo"; tempoMs: number; duracaoMs: number | null }
  | { fase: "enviando" }
  | { fase: "enviado" };

/**
 * Outro ângulo da mesma sessão (decisão EE11): o vídeo é medido no navegador (largura, altura e fps, sem o motor) e
 * enviado com a declaração sobre terceiros vigente. Só o titular; a API exige o consentimento de serviço.
 */
function AdicionarAngulo({ dojoId, sessaoId }: { dojoId: string; sessaoId: string }) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const idArquivo = useId();
  const idDeclaracao = useId();
  const video = useRef<HTMLVideoElement>(null);
  const controle = useRef<AbortController | null>(null);
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [declarou, setDeclarou] = useState(false);
  const [etapa, setEtapa] = useState<Etapa>({ fase: "escolher" });
  const [falha, setFalha] = useState<string | null>(null);
  const termos = useQuery({
    queryKey: ["termos"],
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/termos", { signal })),
  });
  const terceiros = termos.data?.find((termo) => termo.chave === "terceiros" && termo.publico === "titular");
  const tipoValido = arquivo !== null && ehTipoDeVideo(arquivo.type);
  const ocupado = etapa.fase === "medindo" || etapa.fase === "enviando";

  const enviar = async () => {
    const elemento = video.current;
    if (arquivo === null || !ehTipoDeVideo(arquivo.type) || terceiros === undefined || elemento === null) {
      return;
    }
    setFalha(null);
    const meu = new AbortController();
    controle.current = meu;
    const endereco = URL.createObjectURL(arquivo);
    try {
      setEtapa({ fase: "medindo", tempoMs: 0, duracaoMs: null });
      const medida = await medirVideo(await fonteDoVideo(elemento, endereco), {
        sinal: meu.signal,
        aoAndar: (tempoMs, duracaoMs) => {
          setEtapa({ fase: "medindo", tempoMs, duracaoMs });
        },
      });
      if (medida.fps === null) {
        setFalha(t("analise.video.indisponivel_fps"));
        setEtapa({ fase: "escolher" });
        return;
      }
      setEtapa({ fase: "enviando" });
      await enviarVideo(cliente, dojoId, sessaoId, {
        arquivo,
        tipo: arquivo.type,
        largura: medida.largura,
        altura: medida.altura,
        fps: medida.fps,
        declaracao: terceiros.versao,
      });
      setEtapa({ fase: "enviado" });
      setArquivo(null);
      setDeclarou(false);
      await consultas.invalidateQueries({ queryKey: chaveSessao(dojoId, sessaoId) });
    } catch (erro) {
      setEtapa({ fase: "escolher" });
      if (!(erro instanceof Cancelado)) {
        setFalha(mensagemErro(t, erro));
      }
    } finally {
      URL.revokeObjectURL(endereco);
      controle.current = null;
    }
  };

  return (
    <fieldset className="flex flex-col gap-2 rounded-md border border-borda p-3 text-sm">
      <legend className="px-1 font-medium">{t("resultado.grade.adicionar")}</legend>
      <p className="text-texto-suave">{t("resultado.grade.adicionar_texto")}</p>
      <label htmlFor={idArquivo}>{t("analise.arquivo")}</label>
      <input
        id={idArquivo}
        type="file"
        accept="video/mp4,video/webm"
        disabled={ocupado}
        onChange={(evento) => {
          setArquivo(evento.currentTarget.files?.[0] ?? null);
          setEtapa({ fase: "escolher" });
          setFalha(null);
        }}
      />
      {arquivo !== null && !tipoValido && <p role="alert">{t("analise.video.indisponivel_tipo")}</p>}
      {termos.isPending ? (
        <Carregando />
      ) : termos.isError || terceiros === undefined ? (
        <FalhaAoCarregar erro={termos.error} tentar={() => void termos.refetch()} />
      ) : (
        <div className="flex flex-col gap-1">
          {terceiros.rascunho && <p className="text-texto-suave">{t("conta.consentimentos.rascunho")}</p>}
          <p className="font-medium">{terceiros.titulo}</p>
          <p className="whitespace-pre-line">{terceiros.texto}</p>
          <div className="flex items-center gap-2">
            <input
              id={idDeclaracao}
              type="checkbox"
              checked={declarou}
              disabled={ocupado}
              onChange={(evento) => {
                setDeclarou(evento.target.checked);
              }}
            />
            <label htmlFor={idDeclaracao}>{t("analise.video.declaro", { versao: terceiros.versao })}</label>
          </div>
        </div>
      )}
      {/* O vídeo é lido aqui, escondido, só para medir. */}
      <video ref={video} className="hidden" muted playsInline aria-hidden="true" />
      {etapa.fase === "medindo" && (
        <p role="status">
          {etapa.duracaoMs === null
            ? t("analise.andamento_sem_duracao", { tempo: decimal(etapa.tempoMs / 1000, 1) })
            : t("analise.andamento", {
                tempo: decimal(etapa.tempoMs / 1000, 1),
                duracao: decimal(etapa.duracaoMs / 1000, 1),
              })}
        </p>
      )}
      {etapa.fase === "enviando" && <p role="status">{t("analise.passos.video")}</p>}
      {etapa.fase === "enviado" && <p role="status">{t("resultado.grade.enviado")}</p>}
      {falha !== null && <p role="alert">{falha}</p>}
      <div className="flex flex-wrap gap-2">
        <Botao type="button" disabled={!tipoValido || !declarou || ocupado} onClick={() => void enviar()}>
          {t("resultado.grade.enviar")}
        </Botao>
        {etapa.fase === "medindo" && (
          <Botao type="button" variante="contorno" onClick={() => controle.current?.abort()}>
            {t("analise.cancelar")}
          </Botao>
        )}
      </div>
    </fieldset>
  );
}

/** Vídeos da sessão (F07-06c, #150; decisão EE11): até 4 lado a lado, sem sincronizar, e outro ângulo para o titular. */
export function VideosDaSessao({ dojoId, sessaoId, titular }: { dojoId: string; sessaoId: string; titular: boolean }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const sessao = useQuery({
    queryKey: chaveSessao(dojoId, sessaoId),
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/sessoes/{sessao_id}", {
          params: { path: { dojo_id: dojoId, sessao_id: sessaoId } },
          signal,
        }),
      ),
  });
  const disponiveis = (sessao.data?.videos ?? [])
    .filter((video) => video.situacao === "disponivel")
    .sort((a, b) => a.criado_em.localeCompare(b.criado_em));
  return (
    <section className="flex flex-col gap-2" aria-labelledby="grade-titulo">
      <h3 id="grade-titulo" className="font-medium">
        {t("resultado.grade.titulo")}
      </h3>
      {sessao.isPending ? (
        <Carregando />
      ) : sessao.isError ? (
        <FalhaAoCarregar erro={sessao.error} tentar={() => void sessao.refetch()} />
      ) : disponiveis.length === 0 ? (
        <p className="text-sm text-texto-suave">{t("resultado.grade.nenhum")}</p>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {disponiveis.slice(0, MAX_VIDEOS).map((video, indice) => (
              <VideoDaSessao key={video.id} dojoId={dojoId} videoId={video.id} numero={indice + 1} />
            ))}
          </div>
          <p className="text-xs text-texto-suave">{t("resultado.grade.sem_sincronia")}</p>
          {disponiveis.length > MAX_VIDEOS && (
            <p className="text-sm">{t("resultado.grade.mais", { n: disponiveis.length - MAX_VIDEOS })}</p>
          )}
        </>
      )}
      {titular && sessao.isSuccess && <AdicionarAngulo dojoId={dojoId} sessaoId={sessaoId} />}
    </section>
  );
}
