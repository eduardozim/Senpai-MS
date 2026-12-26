import { useRef, useState } from "react";
import { Link } from "react-router";
import { useTranslation } from "react-i18next";

import {
  contagemFundidaPorLado,
  logoAposInterrupcao,
  PILARES_FUNDIDA,
  type DocumentoFundido,
  type GolpeFundido,
  type Tecnica,
  type VereditoDaCamera,
} from "../../analise/documento";
import { useNumeros } from "../../numeros";
import { caminhoResultado } from "./caminhos";
import { MarcaLado, porcento, TabelaContagem, useMotivo } from "./detalhe";
import { VideosDaSessao, type PedidoTempo } from "./grade";
import { AvisoInterrupcoes } from "./interrupcoes";
import { LadoDaLuta } from "./lado";

const COLUNAS = ["VALIDO", "INVALIDO", "INCONCLUSIVO"] as const;

/** Motivo da fusão (por ângulo, do quórum ou da técnica): traduzido quando conhecido, senão o código como veio. */
function useMotivoFusao() {
  const { t } = useTranslation();
  const motivo = useMotivo();
  return (codigo: string) => t(`resultado.fundida.motivos.${codigo}`, { defaultValue: motivo(codigo) });
}

function useTecnica() {
  const { t } = useTranslation();
  return (tecnica: Tecnica | null) =>
    tecnica === null ? t("resultado.fundida.sem_tipo") : t(`resultado.tipos.${tecnica}`);
}

/** O número do ângulo na fusão: o rótulo que o documento guardou (a ordem dos vídeos na grade no pedido). */
function useRotulo(documento: DocumentoFundido) {
  const rotulos = new Map(documento.cameras.map((camera) => [camera.camera_id, camera.label]));
  return (cameraId: string) => rotulos.get(cameraId) ?? cameraId;
}

function DaCamera({ camera, rotulo }: { camera: VereditoDaCamera; rotulo: string }) {
  const { t } = useTranslation();
  const motivo = useMotivoFusao();
  const tecnica = useTecnica();
  return (
    <li className="flex flex-col gap-1">
      <p className="font-medium">
        {t("resultado.fundida.camera_veredito", { n: rotulo, veredito: t(`resultado.vereditos.${camera.status}`) })}
      </p>
      {camera.reason !== null && <p>{t("resultado.fundida.motivo", { motivo: motivo(camera.reason) })}</p>}
      <p>{t("resultado.fundida.camera_tecnica", { tecnica: tecnica(camera.technique) })}</p>
      <p className="text-texto-suave">{t("resultado.fundida.camera_quadros", { n: camera.observed_frames })}</p>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3">
        {PILARES_FUNDIDA.map((pilar) => {
          const medida = camera.pillars[pilar];
          return (
            <div key={pilar} className="contents">
              <dt className="text-texto-suave">{t(`resultado.pilares.${pilar}`)}</dt>
              <dd>
                {medida === null || medida.value === null
                  ? t("resultado.nao_medido", { motivo: motivo(medida?.reason ?? "nao_informado") })
                  : porcento(medida.value)}
                {medida?.approximation === true && ` · ${t("resultado.aproximado")}`}
              </dd>
            </div>
          );
        })}
      </dl>
    </li>
  );
}

function GolpeDaLuta({
  golpe,
  numero,
  rotulo,
  interrompidos,
  verNosVideos,
}: {
  golpe: GolpeFundido;
  /** Ângulos que voltaram de uma interrupção logo antes deste golpe. */
  interrompidos: string[];
  numero: number;
  rotulo: (cameraId: string) => string;
  verNosVideos: (tempoMs: number) => void;
}) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  const motivo = useMotivoFusao();
  const tecnica = useTecnica();
  return (
    <li className="flex flex-col gap-2 rounded-md border border-borda p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">
          {t("resultado.fundida.golpe", { n: numero, tipo: tecnica(golpe.technique) })}
        </span>
        <MarcaLado lado={golpe.attacker_id} />
        <span className="font-medium">{t(`resultado.vereditos.${golpe.status}`)}</span>
        <button
          type="button"
          className="rounded border border-borda px-1.5 text-xs underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-secundaria"
          onClick={() => {
            verNosVideos(golpe.impact_ms);
          }}
        >
          {t("resultado.fundida.ver_nos_videos", { tempo: decimal(golpe.impact_ms / 1000, 2) })}
        </button>
      </div>
      <p>
        {t("resultado.fundida.quorum", { v: golpe.valid_cameras, n: golpe.num_cameras, q: golpe.required_quorum })}
        {golpe.inconclusive_cameras > 0 &&
          ` · ${t("resultado.fundida.inconclusivos", { n: golpe.inconclusive_cameras })}`}
      </p>
      {interrompidos.map((n) => (
        <p key={n}>{t("resultado.interrupcao.logo_apos_angulo", { n })}</p>
      ))}
      {golpe.reason !== null && <p>{t("resultado.fundida.motivo", { motivo: motivo(golpe.reason) })}</p>}
      {golpe.technique_reason !== null && (
        <p>{t("resultado.fundida.tecnica", { motivo: motivo(golpe.technique_reason) })}</p>
      )}
      <div className="flex flex-col gap-1">
        <p className="text-texto-suave">{t("resultado.fundida.medias")}</p>
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
          {PILARES_FUNDIDA.map((pilar) => {
            const nota = golpe.pillars[pilar];
            return (
              <div key={pilar} className="contents">
                <dt className="text-texto-suave">{t(`resultado.pilares.${pilar}`)}</dt>
                <dd>
                  {nota === null ? t("resultado.nao_medido", { motivo: motivo("nao_informado") }) : porcento(nota)}
                </dd>
              </div>
            );
          })}
        </dl>
      </div>
      {golpe.joint_score !== null && (
        <p>{t("resultado.fundida.nota_conjunta", { nota: decimal(golpe.joint_score, 2) })}</p>
      )}
      {golpe.fumikomi_offset_ms !== null && (
        <p>{t("resultado.fundida.fumikomi", { ms: decimal(golpe.fumikomi_offset_ms, 0) })}</p>
      )}
      <details>
        <summary className="cursor-pointer">{t("resultado.fundida.detalhes")}</summary>
        <ul className="mt-2 flex flex-col gap-3">
          {golpe.cameras.map((camera) => (
            <DaCamera key={camera.camera_id} camera={camera} rotulo={rotulo(camera.camera_id)} />
          ))}
        </ul>
      </details>
    </li>
  );
}

interface Props {
  dojoId: string;
  analiseId: string;
  sessaoId: string;
  titular: boolean;
  documento: DocumentoFundido;
}

/**
 * Resultado da análise fundida dos ângulos da luta (F08-05b, #221; R2): golpes por lado e veredito, os ângulos usados,
 * cada golpe com o quórum, os motivos e o que cada ângulo viu, e a grade dos vídeos, que "Ver nos vídeos" leva ao
 * instante do golpe. Sem player de esqueleto: a fundida não tem vídeo nem pose próprios (F6).
 */
export function TelaFundida({ dojoId, analiseId, sessaoId, titular, documento }: Props) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  const grade = useRef<HTMLDivElement>(null);
  const [pedido, setPedido] = useState<PedidoTempo | null>(null);
  const rotulo = useRotulo(documento);
  const verNosVideos = (tempoMs: number) => {
    setPedido((anterior) => ({ ms: tempoMs, vez: (anterior?.vez ?? 0) + 1 }));
    grade.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm">{t("resultado.fundida.aviso")}</p>
      <TabelaContagem contagem={contagemFundidaPorLado(documento)} colunas={COLUNAS} />

      <section className="flex flex-col gap-2" aria-labelledby="fundida-angulos">
        <h3 id="fundida-angulos" className="font-medium">
          {t("resultado.fundida.angulos")}
        </h3>
        <ul className="flex flex-col gap-1 text-sm">
          {documento.cameras.map((camera) => (
            <li key={camera.camera_id} className="flex flex-wrap gap-x-2">
              <span className="font-medium">{t("resultado.fundida.angulo", { n: camera.label })}</span>
              <span>{t("resultado.fundida.deslocamento", { ms: decimal(camera.offset_ms, 0) })}</span>
              <span>{t("resultado.fundida.quadros", { n: camera.frames })}</span>
              {camera.sides_swapped && <span>{t("resultado.fundida.lados_trocados")}</span>}
              {camera.analysis_id !== null && (
                <Link className="underline" to={caminhoResultado(dojoId, camera.analysis_id)}>
                  {t("resultado.fundida.ver_angulo")}
                </Link>
              )}
            </li>
          ))}
        </ul>
        {documento.cameras.map((camera) => (
          <AvisoInterrupcoes key={camera.camera_id} interrupcoes={camera.interruptions} angulo={camera.label} />
        ))}
        <p className="text-xs text-texto-suave">
          {t("resultado.fundida.parametros", {
            janela: decimal(documento.fusion.window_ms, 0),
            intervalo: decimal(documento.fusion.cooldown_ms, 0),
          })}
        </p>
      </section>

      <section className="flex flex-col gap-2" aria-labelledby="fundida-golpes">
        <h3 id="fundida-golpes" className="font-medium">
          {t("resultado.fundida.golpes")}
        </h3>
        {documento.strikes.length === 0 ? (
          <p className="text-sm text-texto-suave">{t("resultado.fundida.sem_golpes")}</p>
        ) : (
          <ol className="flex flex-col gap-2">
            {documento.strikes.map((golpe, indice) => (
              <GolpeDaLuta
                key={`${golpe.attacker_id}-${String(golpe.impact_ms)}`}
                golpe={golpe}
                numero={indice + 1}
                rotulo={rotulo}
                interrompidos={documento.cameras
                  // As interrupções estão no tempo do vídeo; o golpe, no tempo comum da grade.
                  .filter((c) => logoAposInterrupcao(c.interruptions, golpe.impact_ms - c.offset_ms))
                  .map((c) => c.label)}
                verNosVideos={verNosVideos}
              />
            ))}
          </ol>
        )}
      </section>

      <LadoDaLuta dojoId={dojoId} sessaoId={sessaoId} titular={titular} />
      <div ref={grade}>
        <VideosDaSessao
          dojoId={dojoId}
          sessaoId={sessaoId}
          titular={titular}
          analiseAtual={analiseId}
          pedidoTempo={pedido}
        />
      </div>
    </div>
  );
}
