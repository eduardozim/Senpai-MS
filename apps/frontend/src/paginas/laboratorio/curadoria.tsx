import { Botao, cn, Estado } from "@senpai/ui";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta } from "../../componentes/campo";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useEnvio } from "../../formulario";
import { CHAVE_LAB, relogio, type FilaDeCuradoria, type Golpe, type Resposta } from "../../laboratorio";
import { PROGRESSO } from "./fila";
import type { VideoPronto } from "./lutadores";
import { VideoDoGolpe, type Velocidade } from "./video-do-golpe";

type Valor = Resposta["resposta"];
type Tecnica = NonNullable<Resposta["tecnica"]>;
type Lutador = Golpe["lutador"];

const VALORES = ["ippon", "invalido", "nao-golpe", "descartar"] as const satisfies readonly Valor[];
const TECNICAS = ["MEN", "KOTE", "DO", "TSUKI"] as const satisfies readonly Tecnica[];
/** Não deu para ver a técnica (LS6); diferente de ainda não ter respondido. */
const SEM_VER = "sem-ver";
const houveGolpe = (valor: Valor | undefined) => valor === "ippon" || valor === "invalido";

interface Escolha {
  resposta: Valor;
  lutador: Lutador | null;
  tecnica: Tecnica | null;
}

function Opcoes<T extends string | number>({
  titulo,
  opcoes,
  valor,
  largas = false,
  aoMudar,
}: {
  titulo: string;
  opcoes: readonly { valor: T; texto: string; ajuda?: ReactNode }[];
  valor: T | undefined;
  /** Com a mesma largura, lado a lado ou, ao lado do vídeo, uma por linha: as que têm explicação. */
  largas?: boolean;
  aoMudar: (valor: T) => void;
}) {
  const nome = useId();
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-2 font-bold @3xl:mb-1">{titulo}</legend>
      <div className={largas ? "grid gap-2 sm:grid-cols-2 @3xl:grid-cols-1 @3xl:gap-1.5" : "flex flex-wrap gap-2"}>
        {opcoes.map((opcao) => (
          <label
            key={opcao.valor}
            className={cn(
              "flex cursor-pointer items-start gap-2 rounded-md border-2 px-3 py-2 @3xl:px-2 @3xl:py-1",
              opcao.valor === valor ? "border-primaria" : "border-borda",
            )}
          >
            <input
              type="radio"
              className="mt-1"
              name={nome}
              value={opcao.valor}
              checked={opcao.valor === valor}
              onChange={() => {
                aoMudar(opcao.valor);
              }}
            />
            <span>
              <span className="block font-medium">{opcao.texto}</span>
              {opcao.ajuda !== undefined && (
                <span className="block text-sm text-texto-suave @3xl:text-xs">{opcao.ajuda}</span>
              )}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** O que foi, quem golpeou e a técnica, nessa ordem. Só quem golpeou já vem marcado (LS5); a técnica, nunca (LO7). */
function Formulario({
  golpe,
  antes,
  enviando,
  nomeDo,
  aoSalvar,
  aoDesistir,
  aoVoltar,
}: {
  golpe: Golpe;
  /** A resposta que está sendo corrigida. */
  antes: Resposta | undefined;
  enviando: boolean;
  nomeDo: (lutador: Lutador, comLado: boolean) => string;
  aoSalvar: (escolha: Escolha) => void;
  aoDesistir: () => void;
  aoVoltar: (() => void) | undefined;
}) {
  const { t } = useTranslation();
  const [resposta, setResposta] = useState<Valor | undefined>(antes?.resposta);
  const [lutador, setLutador] = useState<Lutador>(antes?.lutador ?? golpe.lutador);
  const [tecnica, setTecnica] = useState<Tecnica | typeof SEM_VER | undefined>(
    antes !== undefined && houveGolpe(antes.resposta) ? (antes.tecnica ?? SEM_VER) : undefined,
  );
  const golpeou = houveGolpe(resposta);
  const completa = resposta !== undefined && (!golpeou || tecnica !== undefined);
  return (
    <form
      className="flex flex-col gap-5 @3xl:gap-3"
      onSubmit={(evento) => {
        evento.preventDefault();
        if (completa) {
          aoSalvar({
            resposta,
            lutador: golpeou ? lutador : null,
            tecnica: golpeou && tecnica !== SEM_VER ? (tecnica ?? null) : null,
          });
        }
      }}
    >
      <Opcoes
        titulo={t("laboratorio.curadoria.o_que_foi")}
        opcoes={VALORES.map((valor) => ({
          valor,
          texto: t(`laboratorio.curadoria.respostas.${valor}`),
          ajuda: t(`laboratorio.curadoria.ajudas.${valor}`),
        }))}
        valor={resposta}
        largas
        aoMudar={setResposta}
      />
      {golpeou && (
        <>
          <Opcoes
            titulo={t("laboratorio.curadoria.quem")}
            opcoes={([1, 2] as const).map((valor) => ({ valor, texto: nomeDo(valor, golpe.lado !== null) }))}
            valor={lutador}
            aoMudar={setLutador}
          />
          <Opcoes
            titulo={t("laboratorio.curadoria.tecnica")}
            opcoes={[
              ...TECNICAS.map((valor) => ({ valor, texto: t(`laboratorio.tecnicas.${valor}`) })),
              { valor: SEM_VER, texto: t("laboratorio.curadoria.sem_ver") },
            ]}
            valor={tecnica}
            aoMudar={setTecnica}
          />
        </>
      )}
      <div className="flex flex-wrap gap-2 sm:justify-end">
        {antes !== undefined ? (
          <Botao type="button" variante="contorno" disabled={enviando} onClick={aoDesistir}>
            {t("laboratorio.curadoria.desistir")}
          </Botao>
        ) : (
          aoVoltar !== undefined && (
            <Botao type="button" variante="contorno" disabled={enviando} onClick={aoVoltar}>
              {t("laboratorio.curadoria.voltar")}
            </Botao>
          )
        )}
        <Botao type="submit" disabled={!completa || enviando}>
          {t(antes === undefined ? "laboratorio.curadoria.salvar" : "laboratorio.curadoria.salvar_correcao")}
        </Botao>
      </div>
    </form>
  );
}

/**
 * Fila de Curadoria (F09 entrega 3, 3b-1, #322 e #324; LO5 a LO9, LS2 a LS12 e LU1 a LU6): um golpe por vez, até 100 por rodada. Cada
 * resposta é salva na hora. Em tela larga, a decisão fica ao lado do vídeo (LV1 a LV5, #330). `versao` muda quando os
 * vídeos ou os golpes deles mudam, e a fila é lida de novo.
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
  const consultas = useQueryClient();
  const chave = [...CHAVE_LAB, "curadoria", versao] as const;
  const [aberta, setAberta] = useState(false);
  const [feitos, setFeitos] = useState(0);
  const [corrigindo, setCorrigindo] = useState<Resposta>();
  const [salva, setSalva] = useState<Resposta>();
  const [velocidade, setVelocidade] = useState<Velocidade>(1);
  const topo = useRef<HTMLDivElement>(null);
  const { erro, enviando, executar } = useEnvio();
  // Em tela estreita, o botão de salvar fica abaixo do vídeo: a cada golpe novo, a página volta ao começo do passo.
  const mostrado = corrigindo?.id ?? feitos;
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

  const { golpes, faltam, respondidos, ultimas, peso } = fila.data;
  const nomeDo = (lutador: Lutador, comLado: boolean) =>
    comLado
      ? t(lutador === 1 ? "laboratorio.lutadores.aka" : "laboratorio.lutadores.shiro")
      : t("laboratorio.lutadores.lutador", { n: lutador });
  const resumo = ({ resposta, lutador, lado, tecnica }: Resposta) =>
    [
      t(`laboratorio.curadoria.respostas.${resposta}`),
      lutador === null ? null : nomeDo(lutador, lado !== null),
      lutador === null
        ? null
        : tecnica === null
          ? t("laboratorio.curadoria.tecnica_sem_ver")
          : t(`laboratorio.tecnicas.${tecnica}`),
    ]
      .filter((parte) => parte !== null)
      .join(", ");

  const golpe = corrigindo?.golpe ?? golpes.at(0);
  const video = videos.find(({ extracao }) => extracao.id === golpe?.extracao_id);
  const total = feitos + golpes.length;

  const mudar = (como: (antes: FilaDeCuradoria) => FilaDeCuradoria) => {
    consultas.setQueryData<FilaDeCuradoria>(chave, (antes) => antes && como(antes));
  };
  const lerDeNovo = async () => {
    setFeitos(0);
    setCorrigindo(undefined);
    await fila.refetch();
  };
  const salvar = (alvo: Golpe, escolha: Escolha) =>
    executar(async () => {
      if (corrigindo !== undefined) {
        const nova = await exigir(
          cliente.POST("/api/v1/admin/laboratorio/curadoria/respostas/{resposta_id}/corrigir", {
            params: { path: { resposta_id: corrigindo.id } },
            body: escolha,
          }),
        );
        mudar((antes) => ({ ...antes, ultimas: [nova, ...antes.ultimas.filter(({ id }) => id !== corrigindo.id)] }));
        setCorrigindo(undefined);
        setSalva(nova);
        return;
      }
      const nova = await exigir(
        cliente.POST("/api/v1/admin/laboratorio/curadoria/respostas", {
          body: { ...escolha, sugestao_id: alvo.sugestao_id },
        }),
      );
      mudar((antes) => ({
        ...antes,
        golpes: antes.golpes.filter(({ sugestao_id }) => sugestao_id !== alvo.sugestao_id),
        faltam: antes.faltam - 1,
        respondidos: antes.respondidos + 1,
        ultimas: [nova, ...antes.ultimas].slice(0, 20),
      }));
      setFeitos(feitos + 1);
      setSalva(nova);
    });
  const corrigir = (resposta: Resposta) => {
    setSalva(undefined);
    setCorrigindo(resposta);
  };
  const ultima = ultimas.at(0);

  if (!aberta) {
    return (
      <div className="flex flex-col gap-3 text-sm">
        <p className="max-w-prose">{t("laboratorio.curadoria.texto")}</p>
        <p className="font-medium">{t("laboratorio.curadoria.contagem", { faltam, respondidos })}</p>
        {peso === null && <Estado tipo="atencao">{t("laboratorio.curadoria.sem_dan")}</Estado>}
        {(faltam > 0 || ultimas.length > 0) && (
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
            {corrigindo !== undefined
              ? t("laboratorio.curadoria.corrigindo", { tempo: relogio(corrigindo.golpe.impacto_ms) })
              : golpes.length > 0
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
      {golpe !== undefined && video === undefined && <Alerta>{t("laboratorio.curadoria.sem_video")}</Alerta>}
      <div className="grid items-start gap-5 @3xl:grid-cols-[minmax(0,2fr)_minmax(17rem,1fr)]">
        {golpe !== undefined && video !== undefined && (
          <VideoDoGolpe
            key={corrigindo?.id ?? golpe.sugestao_id}
            arquivo={video.arquivo}
            extracao={video.extracao}
            golpe={golpe}
            nome={nomeDo(golpe.lutador, golpe.lado !== null)}
            tecnica={t(
              golpe.tecnica === null ? "laboratorio.curadoria.golpe" : `laboratorio.tecnicas.${golpe.tecnica}`,
            )}
            velocidade={velocidade}
            parado={!visivel}
            aoMudarVelocidade={setVelocidade}
          />
        )}
        <div className="flex min-w-0 flex-col gap-3">
          {golpe !== undefined && (
            <Formulario
              key={`f${corrigindo?.id ?? golpe.sugestao_id}`}
              golpe={golpe}
              antes={corrigindo}
              enviando={enviando}
              nomeDo={nomeDo}
              aoSalvar={(escolha) => void salvar(golpe, escolha)}
              aoDesistir={() => {
                setCorrigindo(undefined);
              }}
              aoVoltar={
                ultima && feitos > 0
                  ? () => {
                      corrigir(ultima);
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
        </div>
      </div>
      <div role="status">
        {salva !== undefined && (
          <Estado tipo="sucesso">
            {t("laboratorio.curadoria.salva", { resposta: resumo(salva) })}{" "}
            {salva.golpe.tecnica !== null &&
              t("laboratorio.curadoria.palpite", {
                tecnica: t(`laboratorio.tecnicas.${salva.golpe.tecnica}`),
              })}{" "}
            {salva.motivos.map((motivo) => t(`laboratorio.duvidas.${motivo}`)).join(" ")}
          </Estado>
        )}
      </div>
      {golpe === undefined && faltam > 0 && (
        <div className="flex sm:justify-end">
          <Botao type="button" onClick={() => void lerDeNovo()}>
            {t("laboratorio.curadoria.mais")}
          </Botao>
        </div>
      )}
      {ultimas.length > 0 && (
        <details>
          <summary className="cursor-pointer font-medium">
            {t("laboratorio.curadoria.ultimas", { n: ultimas.length })}
          </summary>
          <ul className="mt-2 flex flex-col gap-1">
            {ultimas.map((resposta) => (
              <li key={resposta.id} className="flex flex-wrap items-center gap-2 border-b border-borda py-1">
                <span>
                  {t("laboratorio.curadoria.em", {
                    tempo: relogio(resposta.golpe.impacto_ms),
                    resposta: resumo(resposta),
                  })}
                </span>
                <Botao
                  type="button"
                  variante="contorno"
                  tamanho="pequeno"
                  className="ml-auto"
                  disabled={enviando}
                  aria-label={t("laboratorio.curadoria.corrigir_de", { tempo: relogio(resposta.golpe.impacto_ms) })}
                  onClick={() => {
                    corrigir(resposta);
                  }}
                >
                  {t("laboratorio.curadoria.corrigir")}
                </Botao>
              </li>
            ))}
          </ul>
        </details>
      )}
      <div className="flex sm:justify-end">
        <Botao
          type="button"
          variante="contorno"
          onClick={() => {
            setAberta(false);
            setCorrigindo(undefined);
            setSalva(undefined);
          }}
        >
          {t("laboratorio.curadoria.parar")}
        </Botao>
      </div>
    </div>
  );
}
