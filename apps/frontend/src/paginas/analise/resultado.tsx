import { Botao } from "@senpai/ui";
import { useQuery } from "@tanstack/react-query";
import { BookOpen } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router";

import { exigir, semPermissao } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { lerDocumento, lerFundido, marcadores, type Documento } from "../../analise/documento";
import type { Analise } from "../../analise/envio";
import { baixar, nomeArquivo, paraJson, paraMarkdown } from "../../analise/exportar";
import { baixarKeypoints } from "../../analise/keypoints";
import { Carregando, FalhaAoCarregar, SemFuncao } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { mensagemErro } from "../../erros";
import { useDojo } from "../dojo/layout";
import { caminhoResultado } from "./caminhos";
import { CorrigirLados } from "./correcao";
import { DetalheLuta, DetalheTreino } from "./detalhe";
import { TelaFundida } from "./fundida";
import { VideosDaSessao } from "./grade";
import { AvisoInterrupcoes } from "./interrupcoes";
import { LadoDaLuta } from "./lado";
import { Player, type ControlePlayer, type Imagem } from "./player";
import { RevisoesDoGolpe } from "./revisoes";
import { useNumeros } from "../../numeros";

type Fonte = "enviado" | "local" | "esqueleto";

/** Diferença de duração acima da qual o arquivo local provavelmente não é o vídeo analisado. */
const TOLERANCIA_DURACAO_MS = 1000;
/** Renovações seguidas da URL do vídeo antes de desistir (a URL vale 5 minutos). */
const MAX_RENOVACOES = 2;

interface PropsTela {
  dojoId: string;
  analiseId: string;
  sessaoId: string;
  ladosInvertidos: boolean;
  /** Kendoca do dojo: dono da análise que abriu (o kendoca só abre as próprias). */
  titular: boolean;
  /** Professor do dojo: revisa os golpes de quem compartilhou. */
  professor: boolean;
  videoId: string | null;
  poseId: string | null;
  documento: Documento;
}

/** Player e detalhes; a fonte da imagem é escolhida aqui (decisão EE5). */
function Tela({
  dojoId,
  analiseId,
  sessaoId,
  ladosInvertidos,
  titular,
  professor,
  videoId,
  poseId,
  documento,
}: PropsTela) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  const { cliente } = useSistema();
  const idArquivo = useId();
  const player = useRef<ControlePlayer>(null);
  const [fonte, setFonte] = useState<Fonte>(videoId === null ? "esqueleto" : "enviado");
  const [local, setLocal] = useState<{ url: string; avisos: string[] } | null>(null);
  const [renovacao, setRenovacao] = useState({ vezes: 0, inicioMs: 0 });

  const keypoints = useQuery({
    queryKey: ["keypoints", dojoId, poseId],
    queryFn: () => baixarKeypoints(cliente, dojoId, poseId ?? ""),
    enabled: poseId !== null,
    staleTime: Infinity,
  });
  const urlVideo = useQuery({
    queryKey: ["video-url", dojoId, videoId],
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/videos/{video_id}/url", {
          params: { path: { dojo_id: dojoId, video_id: videoId ?? "" } },
          signal,
        }),
      ),
    enabled: fonte === "enviado" && videoId !== null,
    staleTime: 0,
    gcTime: 0,
  });

  // Golpes guardados como eventos, para as revisões (F07-06c): ligados ao documento pelo `evaluation_id`.
  const luta = documento.schema_version === "match-analysis.v1";
  const eventos = useQuery({
    queryKey: ["eventos", dojoId, analiseId],
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/analises/{analise_id}/eventos", {
          params: { path: { dojo_id: dojoId, analise_id: analiseId } },
          signal,
        }),
      ),
    enabled: luta,
  });
  const eventoDoGolpe = useMemo(() => {
    const mapa = new Map<string, string>();
    for (const evento of eventos.data ?? []) {
      const id = evento.dados.evaluation_id;
      if (evento.tipo === "golpe" && typeof id === "string") {
        mapa.set(id, evento.id);
      }
    }
    return mapa;
  }, [eventos.data]);

  // O endereço do arquivo local vale enquanto ele estiver escolhido.
  useEffect(() => {
    if (local === null) {
      return;
    }
    return () => {
      URL.revokeObjectURL(local.url);
    };
  }, [local]);

  const lista = useMemo(() => marcadores(documento), [documento]);
  const quadros = keypoints.data ?? null;
  const duracaoMs = documento.read.last_timestamp_ms ?? quadros?.at(-1)?.timestamp_ms ?? 0;
  const { width: largura, height: altura } = documento.video;
  const irPara = (tempoMs: number) => player.current?.irPara(tempoMs);

  let imagem: Imagem | null = { tipo: "esqueleto" };
  let chave = "esqueleto";
  if (fonte === "enviado") {
    imagem = urlVideo.data === undefined ? null : { tipo: "video", url: urlVideo.data.url };
    chave = urlVideo.data?.url ?? "enviado";
  } else if (fonte === "local") {
    imagem = local === null ? null : { tipo: "video", url: local.url };
    chave = local?.url ?? "local";
  }

  const escolherArquivo = (arquivo: File | undefined) => {
    setLocal(arquivo === undefined ? null : { url: URL.createObjectURL(arquivo), avisos: [] });
  };

  /** Confere o arquivo local com o documento: dimensões e duração. A identidade não é conferida (sem SHA-256). */
  const conferirLocal = (video: { largura: number; altura: number; duracaoMs: number }) => {
    if (fonte !== "local" || local === null) {
      return;
    }
    const avisos: string[] = [];
    if (video.largura !== largura || video.altura !== altura) {
      avisos.push(
        t("resultado.fonte.dimensoes_diferentes", {
          video: `${String(video.largura)}×${String(video.altura)}`,
          analise: `${String(largura)}×${String(altura)}`,
        }),
      );
    }
    if (Number.isFinite(video.duracaoMs) && Math.abs(video.duracaoMs - duracaoMs) > TOLERANCIA_DURACAO_MS) {
      avisos.push(
        t("resultado.fonte.duracao_diferente", {
          video: decimal(video.duracaoMs / 1000, 1),
          analise: decimal(duracaoMs / 1000, 1),
        }),
      );
    }
    setLocal({ ...local, avisos });
  };

  const falhouVideo = (tempoMs: number) => {
    if (fonte === "enviado" && renovacao.vezes < MAX_RENOVACOES) {
      setRenovacao({ vezes: renovacao.vezes + 1, inicioMs: tempoMs });
      void urlVideo.refetch();
    } else if (fonte === "enviado") {
      setRenovacao({ vezes: MAX_RENOVACOES + 1, inicioMs: tempoMs });
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <fieldset className="flex flex-col gap-2">
        <legend className="font-medium">{t("resultado.fonte.titulo")}</legend>
        <div className="flex flex-wrap gap-4 text-sm">
          {(["enviado", "local", "esqueleto"] as const).map((opcao) => (
            <label key={opcao} className="flex items-center gap-1">
              <input
                type="radio"
                name="fonte"
                value={opcao}
                checked={fonte === opcao}
                disabled={opcao === "enviado" && videoId === null}
                onChange={() => {
                  setFonte(opcao);
                  setRenovacao({ vezes: 0, inicioMs: 0 });
                }}
              />
              {t(`resultado.fonte.${opcao}`)}
            </label>
          ))}
        </div>
        {videoId === null && <p className="text-sm text-texto-suave">{t("resultado.fonte.sem_video_enviado")}</p>}
        {fonte === "local" && (
          <div className="flex flex-col gap-1 text-sm">
            <label htmlFor={idArquivo}>{t("resultado.fonte.arquivo")}</label>
            <input
              id={idArquivo}
              type="file"
              accept="video/*"
              onChange={(evento) => {
                escolherArquivo(evento.currentTarget.files?.[0]);
              }}
            />
            <p role="note" className="text-texto-suave">
              {t("resultado.fonte.identidade")}
            </p>
            {local?.avisos.map((aviso) => (
              <p key={aviso} role="alert">
                {aviso}
              </p>
            ))}
          </div>
        )}
        {fonte === "enviado" && urlVideo.isError && (
          <p role="alert" className="text-sm">
            {mensagemErro(t, urlVideo.error)}
          </p>
        )}
        {fonte === "enviado" && renovacao.vezes > MAX_RENOVACOES && (
          <p role="alert" className="text-sm">
            {t("resultado.fonte.video_falhou")}
          </p>
        )}
      </fieldset>

      {keypoints.isError && (
        <p role="alert" className="text-sm">
          {t("resultado.keypoints_falharam", { motivo: mensagemErro(t, keypoints.error) })}
        </p>
      )}
      {poseId !== null && keypoints.isPending && (
        <p role="status" className="text-sm">
          {t("resultado.carregando_keypoints")}
        </p>
      )}

      {imagem !== null && (
        <Player
          key={chave}
          ref={player}
          imagem={imagem}
          quadros={quadros}
          largura={largura}
          altura={altura}
          duracaoMs={duracaoMs}
          marcadores={lista}
          interrupcoes={documento.interruptions}
          inicioMs={fonte === "enviado" ? renovacao.inicioMs : 0}
          aoFalharVideo={falhouVideo}
          aoCarregarVideo={conferirLocal}
        />
      )}

      {documento.schema_version === "match-analysis.v1" ? (
        <>
          {eventos.isError && (
            <p role="alert" className="text-sm">
              {t("resultado.revisoes.indisponiveis", { motivo: mensagemErro(t, eventos.error) })}
            </p>
          )}
          <DetalheLuta
            documento={documento}
            irPara={irPara}
            extra={(golpe) => {
              const eventoId = eventoDoGolpe.get(golpe.evaluation.evaluation_id);
              return eventoId === undefined ? null : (
                <RevisoesDoGolpe
                  dojoId={dojoId}
                  eventoId={eventoId}
                  original={golpe.evaluation.decision.status}
                  podeRevisar={professor}
                />
              );
            }}
          />
          <LadoDaLuta dojoId={dojoId} sessaoId={sessaoId} titular={titular} />
          {titular && poseId !== null && (
            <CorrigirLados dojoId={dojoId} analiseId={analiseId} invertida={ladosInvertidos} />
          )}
        </>
      ) : (
        <DetalheTreino documento={documento} irPara={irPara} />
      )}
      <VideosDaSessao dojoId={dojoId} sessaoId={sessaoId} titular={titular} analiseAtual={analiseId} />
    </div>
  );
}

/**
 * Resultado da análise (F07-06b, #150; decisões EE4 a EE9): cabeçalho, player com o esqueleto e a linha do tempo,
 * e o detalhe da luta ou do treino. Abre para o titular e para quem tem o compartilhamento (a API confere).
 */
export function ResultadoAnalise() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const { dojo, papeis, pode, desligada } = useDojo();
  const datas = useDatas();
  const { analiseId = "" } = useParams();
  const consulta = useQuery({
    queryKey: ["analise", dojo.id, analiseId],
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/analises/{analise_id}", {
          params: { path: { dojo_id: dojo.id, analise_id: analiseId } },
          signal,
        }),
      ),
  });
  if (consulta.isPending) {
    return <Carregando />;
  }
  if (consulta.isError) {
    return semPermissao(consulta.error) && desligada("ver_analises") ? (
      <SemFuncao desligada />
    ) : (
      <FalhaAoCarregar erro={consulta.error} tentar={() => void consulta.refetch()} />
    );
  }
  const analise = consulta.data;
  const documento = lerDocumento(analise.documento);
  // A análise fundida dos ângulos tem tela própria (F08-05b, #221; R2).
  const fundido = lerFundido(analise.documento);
  const tipo = analise.esquema === "training-analysis.v1" ? "treino" : "luta";
  const titulo =
    fundido === null ? t(`resultado.titulo_${tipo}`) : t("resultado.titulo_fundida", { n: fundido.cameras.length });
  const ressalvas = documento?.flags ?? fundido?.flags ?? [];

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-1.5 rounded-lg border border-borda bg-superficie p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-xl font-bold">{titulo}</h2>
          <Link
            to="/guia?secao=resultados"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-secundaria underline underline-offset-4"
          >
            <BookOpen aria-hidden="true" className="size-4" />
            {t("guia.atalho_resultados")}
          </Link>
        </div>
        <p className="text-sm text-texto-suave">
          {t("resultado.criada_em", { data: datas.instante(analise.criada_em) })}
          {analise.perfil !== null &&
            ` · ${t("resultado.perfil", { nome: analise.perfil.nome, versao: analise.perfil.versao })}`}
        </p>
        {analise.lados_invertidos && <p className="text-sm">{t("resultado.lados_invertidos")}</p>}
        {analise.substitui_id !== null && (
          <p className="text-sm">
            <Link to={caminhoResultado(dojo.id, analise.substitui_id)} className="underline">
              {t("resultado.ver_original")}
            </Link>
          </p>
        )}
        {/* A lista (F07-07b): o kendoca vê as próprias; professor e gestor, as de quem compartilhou. */}
        {(papeis.includes("kendoca") || papeis.includes("professor") || papeis.includes("gestor")) && (
          <p className="text-sm">
            <Link to={`/dojo/${dojo.id}/analises`} className="underline">
              {t("resultado.voltar_lista")}
            </Link>
          </p>
        )}
      </div>
      {documento !== null && <Exportar analise={analise} documento={documento} />}
      {ressalvas.length > 0 && (
        <div className="flex flex-col gap-1">
          <h3 className="font-medium">{t("analise.resumo.ressalvas")}</h3>
          <ul className="list-disc pl-5 text-sm">
            {ressalvas.map((flag) => (
              <li key={flag}>{t(`analise.resumo.flags.${flag}`, { defaultValue: flag })}</li>
            ))}
          </ul>
        </div>
      )}
      <AvisoInterrupcoes interrupcoes={documento?.interruptions} />
      {fundido !== null ? (
        <TelaFundida
          dojoId={dojo.id}
          analiseId={analise.id}
          sessaoId={analise.sessao_id}
          titular={papeis.includes("kendoca")}
          documento={fundido}
        />
      ) : documento === null ? (
        <p role="alert">{t("resultado.esquema_desconhecido", { esquema: analise.esquema })}</p>
      ) : (
        <Tela
          dojoId={dojo.id}
          analiseId={analise.id}
          sessaoId={analise.sessao_id}
          ladosInvertidos={analise.lados_invertidos}
          titular={papeis.includes("kendoca")}
          professor={pode("revisar_golpes")}
          videoId={analise.video_id}
          poseId={analise.pose_id}
          documento={documento}
        />
      )}
    </div>
  );
}

/** Exportação em JSON e Markdown, feita no navegador (F07-07b, #154; decisão FF4). */
function Exportar({ analise, documento }: { analise: Analise; documento: Documento }) {
  const { t } = useTranslation();
  const datas = useDatas();
  const numeros = useNumeros();
  return (
    <div className="flex flex-col gap-1">
      <div className="flex flex-wrap gap-2">
        <Botao
          type="button"
          variante="contorno"
          onClick={() => {
            baixar(nomeArquivo(analise, "json"), paraJson(analise), "application/json");
          }}
        >
          {t("resultado.exportar.json")}
        </Botao>
        <Botao
          type="button"
          variante="contorno"
          onClick={() => {
            const texto = paraMarkdown(analise, documento, {
              t,
              instante: datas.instante,
              decimal: numeros.decimal,
              agora: new Date().toISOString(),
            });
            baixar(nomeArquivo(analise, "md"), texto, "text/markdown");
          }}
        >
          {t("resultado.exportar.markdown")}
        </Botao>
      </div>
      <p className="text-xs text-texto-suave">{t("resultado.exportar.aviso")}</p>
    </div>
  );
}

/** Botão "Ver o resultado", no fim da nova análise. */
export function VerResultado({ dojoId, analiseId }: { dojoId: string; analiseId: string }) {
  const { t } = useTranslation();
  return (
    <Botao asChild>
      <Link to={caminhoResultado(dojoId, analiseId)}>{t("resultado.ver")}</Link>
    </Botao>
  );
}
