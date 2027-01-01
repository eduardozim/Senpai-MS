import { Botao, Estado } from "@senpai/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta } from "../../componentes/campo";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useEnvio } from "../../formulario";
import {
  CHAVE_LAB,
  relogio,
  type FilaDeCuradoria,
  type Lance,
  type Marca,
  type MarcasDoVideo,
  type NovoGolpe,
} from "../../laboratorio";
import { PROGRESSO } from "./fila";
import { LanceAberto } from "./lance";
import type { VideoPronto } from "./lutadores";
import { useDizer } from "./perguntas";
import type { Velocidade } from "./velocidades";

/** Um golpe até esta distância das pontas do lance ainda é dele, como no servidor. */
const NA_PONTA_MS = 500;
const ULTIMOS = 20;

const comeco = (lance: Lance) => lance.sugestoes.at(0)?.impacto_ms ?? 0;

/** O mesmo lance, com os golpes do vídeo como estão agora. */
function comGolpes(lance: Lance, { extracao_id, golpes }: MarcasDoVideo): Lance {
  const ate = lance.sugestoes.at(-1)?.impacto_ms ?? 0;
  return lance.extracao_id === extracao_id
    ? { ...lance, golpes: golpes.filter(({ ms }) => ms >= comeco(lance) - NA_PONTA_MS && ms <= ate + NA_PONTA_MS) }
    : lance;
}

/**
 * Revisão dos golpes (F09 entrega 3; lances, #334, LX1 a LX7): a IA procura, e a pessoa tira a dúvida de um lance por
 * vez, até 100 por rodada. Cada resposta é salva na hora. Em tela larga, a decisão fica ao lado do vídeo (LV1 a LV5).
 * `versao` muda quando os vídeos ou os golpes deles mudam, e a fila é lida de novo.
 */
export function Curadoria({
  videos,
  versao,
  visivel,
}: {
  videos: readonly VideoPronto[];
  versao: string;
  visivel: boolean;
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const dizer = useDizer();
  const consultas = useQueryClient();
  const chave = [...CHAVE_LAB, "curadoria", versao] as const;
  const [aberta, setAberta] = useState(false);
  const [feitos, setFeitos] = useState(0);
  const [revendo, setRevendo] = useState<Lance>();
  const [salvo, setSalvo] = useState<Lance>();
  const [velocidade, setVelocidade] = useState<Velocidade>(1);
  const topo = useRef<HTMLDivElement>(null);
  const { erro, enviando, executar } = useEnvio();
  // Em tela estreita, a decisão fica abaixo do vídeo: a cada lance novo, a página volta ao começo do passo.
  const mostrado = revendo?.id ?? feitos;
  const anterior = useRef(mostrado);
  useEffect(() => {
    if (anterior.current !== mostrado) {
      anterior.current = mostrado;
      topo.current?.scrollIntoView({ block: "start" });
    }
  }, [mostrado]);
  const fila = useQuery({
    queryKey: chave,
    queryFn: ({ signal }) =>
      exigir(
        cliente.POST("/api/v1/admin/laboratorio/curadoria/fila", {
          body: { extracoes: videos.map(({ extracao }) => extracao.id) },
          signal,
        }),
      ),
    staleTime: Infinity,
  });
  if (fila.isPending) {
    return <Carregando />;
  }
  if (fila.isError) {
    return <FalhaAoCarregar erro={fila.error} tentar={() => void fila.refetch()} />;
  }

  const { lances, faltam, respondidos, guardados, ultimos, peso } = fila.data;
  const resumo = ({ golpes }: Lance) =>
    golpes.length === 0
      ? t("laboratorio.curadoria.sem_golpe")
      : golpes.map((golpe) => dizer.golpe(golpe, golpe.lado !== null)).join("; ");

  const lance = revendo ?? lances.at(0);
  const video = videos.find(({ extracao }) => extracao.id === lance?.extracao_id);
  const total = feitos + lances.length;

  const mudar = (como: (antes: FilaDeCuradoria) => FilaDeCuradoria) => {
    consultas.setQueryData<FilaDeCuradoria>(chave, (antes) => antes && como(antes));
  };
  const lerDeNovo = async () => {
    setFeitos(0);
    setRevendo(undefined);
    await fila.refetch();
  };
  const naLutaInteira = () => void consultas.invalidateQueries({ queryKey: [...CHAVE_LAB, "marcas"] });
  const responder = (alvo: Lance, golpes: NovoGolpe[], resto: "nao-golpe" | "descartar") =>
    executar(async () => {
      const novo = await exigir(
        cliente.POST("/api/v1/admin/laboratorio/curadoria/lances", {
          body: {
            extracao_id: alvo.extracao_id,
            sugestoes: alvo.sugestoes.map(({ sugestao_id }) => sugestao_id),
            golpes,
            resto,
          },
        }),
      );
      naLutaInteira();
      const daFila = revendo === undefined;
      mudar((antes) => ({
        ...antes,
        lances: antes.lances.filter(({ id }) => id !== alvo.id),
        faltam: antes.faltam - (daFila ? 1 : 0),
        respondidos: antes.respondidos + (daFila ? 1 : 0),
        ultimos: [novo, ...antes.ultimos.filter(({ id }) => id !== alvo.id)].slice(0, ULTIMOS),
      }));
      setRevendo(undefined);
      setSalvo(novo);
      if (daFila) {
        setFeitos(feitos + 1);
      }
    });
  const mudarMarca = async (pedir: () => Promise<MarcasDoVideo>) => {
    let deu = false;
    await executar(async () => {
      const marcas = await pedir();
      naLutaInteira();
      mudar((antes) => ({
        ...antes,
        lances: antes.lances.map((l) => comGolpes(l, marcas)),
        ultimos: antes.ultimos.map((l) => comGolpes(l, marcas)),
      }));
      setRevendo((antes) => antes && comGolpes(antes, marcas));
      deu = true;
    });
    return deu;
  };
  const corrigir = ({ id }: Marca, body: NovoGolpe) =>
    mudarMarca(() =>
      exigir(
        cliente.POST("/api/v1/admin/laboratorio/curadoria/marcas/{resposta_id}/corrigir", {
          params: { path: { resposta_id: id } },
          body,
        }),
      ),
    );
  const apagar = ({ id }: Marca) =>
    mudarMarca(() =>
      exigir(
        cliente.POST("/api/v1/admin/laboratorio/curadoria/marcas/{resposta_id}/apagar", {
          params: { path: { resposta_id: id } },
        }),
      ),
    );
  const rever = (alvo: Lance) => {
    setSalvo(undefined);
    setRevendo(alvo);
  };
  const ultimo = ultimos.at(0);

  if (!aberta) {
    return (
      <div className="flex flex-col gap-3 text-sm">
        <p className="max-w-prose">{t("laboratorio.curadoria.texto")}</p>
        <p className="font-medium">{t("laboratorio.curadoria.contagem", { faltam, respondidos })}</p>
        {guardados > 0 && (
          <p className="max-w-prose text-texto-suave">{t("laboratorio.curadoria.guardados", { n: guardados })}</p>
        )}
        {peso === null && <Estado tipo="atencao">{t("laboratorio.curadoria.sem_dan")}</Estado>}
        {(faltam > 0 || ultimos.length > 0) && (
          <div className="flex sm:justify-end">
            <Botao
              type="button"
              onClick={() => {
                setAberta(true);
              }}
            >
              {t(respondidos > 0 ? "laboratorio.curadoria.continuar" : "laboratorio.curadoria.comecar")}
            </Botao>
          </div>
        )}
      </div>
    );
  }

  return (
    <div ref={topo} className="@container flex scroll-mt-48 flex-col gap-5 text-sm sm:scroll-mt-32 lg:scroll-mt-16">
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="font-bold">
            {revendo !== undefined
              ? t("laboratorio.curadoria.revendo", { tempo: relogio(comeco(revendo)) })
              : lances.length > 0
                ? t("laboratorio.curadoria.progresso", { n: feitos + 1, total })
                : t(faltam > 0 ? "laboratorio.curadoria.rodada_fim" : "laboratorio.curadoria.fim")}
          </p>
          <p className="text-texto-suave">{t("laboratorio.curadoria.contagem", { faltam, respondidos })}</p>
        </div>
        {total > 0 && (
          <progress
            aria-label={t("laboratorio.curadoria.andamento")}
            className={PROGRESSO}
            max={total}
            value={feitos}
          />
        )}
        {peso === null && <Estado tipo="atencao">{t("laboratorio.curadoria.sem_dan")}</Estado>}
      </div>
      {lance !== undefined && video === undefined && <Alerta>{t("laboratorio.curadoria.sem_video")}</Alerta>}
      {lance !== undefined && video !== undefined && (
        <LanceAberto
          key={`${revendo === undefined ? "fila" : "revendo"}-${lance.id}`}
          arquivo={video.arquivo}
          extracao={video.extracao}
          lance={lance}
          velocidade={velocidade}
          parado={!visivel}
          enviando={enviando}
          reaberto={revendo !== undefined}
          aoMudarVelocidade={setVelocidade}
          aoResponder={(golpes, resto) => void responder(lance, golpes, resto)}
          aoCorrigir={corrigir}
          aoApagar={apagar}
          aoVoltar={
            revendo !== undefined
              ? () => {
                  setRevendo(undefined);
                }
              : ultimo !== undefined && feitos > 0
                ? () => {
                    rever(ultimo);
                  }
                : undefined
          }
        />
      )}
      {erro !== null && (
        <div className="flex flex-wrap items-center gap-2">
          <Alerta>{erro}</Alerta>
          <Botao type="button" variante="contorno" tamanho="pequeno" onClick={() => void lerDeNovo()}>
            {t("laboratorio.curadoria.ler_de_novo")}
          </Botao>
        </div>
      )}
      <div role="status">
        {salvo !== undefined && (
          <Estado tipo="sucesso">
            {t("laboratorio.curadoria.salva", { resposta: resumo(salvo) })}{" "}
            {salvo.motivos.map((motivo) => t(`laboratorio.duvidas.${motivo}`)).join(" ")}
          </Estado>
        )}
      </div>
      {lance === undefined && faltam > 0 && (
        <div className="flex sm:justify-end">
          <Botao type="button" onClick={() => void lerDeNovo()}>
            {t("laboratorio.curadoria.mais")}
          </Botao>
        </div>
      )}
      {ultimos.length > 0 && (
        <details>
          <summary className="cursor-pointer font-medium">
            {t("laboratorio.curadoria.ultimas", { n: ultimos.length })}
          </summary>
          <ul className="mt-2 flex flex-col gap-1">
            {ultimos.map((feito) => {
              const tempo = relogio(comeco(feito));
              return (
                <li key={feito.id} className="flex flex-wrap items-center gap-2 border-b border-borda py-1">
                  <span>{t("laboratorio.curadoria.em", { tempo, resposta: resumo(feito) })}</span>
                  <Botao
                    type="button"
                    variante="contorno"
                    tamanho="pequeno"
                    className="ml-auto"
                    disabled={enviando}
                    aria-label={t("laboratorio.curadoria.rever_de", { tempo })}
                    onClick={() => {
                      rever(feito);
                    }}
                  >
                    {t("laboratorio.curadoria.rever")}
                  </Botao>
                </li>
              );
            })}
          </ul>
        </details>
      )}
      <div className="flex sm:justify-end">
        <Botao
          type="button"
          variante="contorno"
          onClick={() => {
            setAberta(false);
            setRevendo(undefined);
            setSalvo(undefined);
          }}
        >
          {t("laboratorio.curadoria.parar")}
        </Botao>
      </div>
    </div>
  );
}
