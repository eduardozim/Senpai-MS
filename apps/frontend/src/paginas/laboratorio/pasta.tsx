import { Botao, Estado } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { useSistema } from "../../api/contexto";
import { Alerta } from "../../componentes/campo";
import { mensagemErro } from "../../erros";
import { useEnvio } from "../../formulario";
import {
  arquivosDaPasta,
  escolherPasta,
  esquecerPasta,
  guardarPasta,
  pastaGuardada,
  podeLer,
  temSeletor,
  type Pasta,
} from "../../importacao/acesso";
import { esquecer, haLembrados } from "../../importacao/lembrados";
import {
  caminhoDo,
  ehVideo,
  lerPasta,
  procurarRegistrados,
  separar,
  type AndamentoLeitura,
  type Separados,
} from "../../importacao/pasta";
import { confirmacaoDe, confirmarPasta, registrarVideos, type Confirmacao } from "../../importacao/registro";
import { useExtracao, type ItemDaFila } from "../../importacao/use-extracao";
import { CHAVE_LAB, ENDERECO_COM_MODELO, GARANTIAS, paraRevisar } from "../../laboratorio";
import { Autorizacoes } from "./autorizacoes";
import { andando, Fila, PROGRESSO } from "./fila";
import { useAcompanhamentos, useMarcas } from "./consultas";
import { Curadoria } from "./curadoria";
import { Lutadores } from "./lutadores";
import { MarcarGolpes } from "./marcar-golpes";
import { Passo } from "./passo";

/** A pasta aberta nesta visita. */
interface Aberta {
  nome: string;
  videos: File[];
  ignorados: number;
}

interface Lista {
  itens: ItemDaFila[];
  novos: number;
  repetidos: Separados["repetidos"];
  ilegiveis: File[];
}

type Etapa =
  | { fase: "escolher" }
  | { fase: "abrindo" }
  | { fase: "vazia" }
  | { fase: "confirmar"; aberta: Aberta }
  | { fase: "lendo"; andamento: AndamentoLeitura }
  | { fase: "registrando"; n: number; total: number }
  | { fase: "parada"; aberta: Aberta }
  | { fase: "falha"; mensagem: string; aberta: Aberta | null }
  | { fase: "lista"; aberta: Aberta; lista: Lista };

/** As quatro garantias numa confirmação só, uma vez por pasta (LG2). Sem ela, nada é lido nem registrado. */
function ConfirmarPasta({ aberta, aoConfirmar }: { aberta: Aberta; aoConfirmar: () => Promise<void> }) {
  const { t } = useTranslation();
  const id = useId();
  const [marcado, setMarcado] = useState(false);
  const { erro, enviando, executar } = useEnvio();
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3 text-sm">
      <h4 id={id} className="text-base font-bold wrap-anywhere">
        {t("laboratorio.pasta.confirmar_titulo", { nome: aberta.nome })}
      </h4>
      <p>{t("laboratorio.pasta.confirmar_texto", { n: aberta.videos.length })}</p>
      <ul className="list-disc pl-5">
        {GARANTIAS.map((garantia) => (
          <li key={garantia}>{t(`laboratorio.garantias.${garantia}`)}</li>
        ))}
      </ul>
      <label className="flex items-start gap-2">
        <input
          type="checkbox"
          className="mt-1"
          checked={marcado}
          onChange={(evento) => {
            setMarcado(evento.currentTarget.checked);
          }}
        />
        <span>{t("laboratorio.pasta.confirmo")}</span>
      </label>
      <p className="text-texto-suave">{t("laboratorio.pasta.confirmar_vale")}</p>
      <Alerta>{erro}</Alerta>
      <div className="flex sm:justify-end">
        <Botao type="button" disabled={!marcado || enviando} onClick={() => void executar(aoConfirmar)}>
          {t("laboratorio.pasta.confirmar")}
        </Botao>
      </div>
    </section>
  );
}

function Arquivos({ titulo, itens }: { titulo: string; itens: { arquivo: File; nota?: string }[] }) {
  if (itens.length === 0) {
    return null;
  }
  return (
    <details>
      <summary className="cursor-pointer font-medium">{titulo}</summary>
      <ul className="mt-2 flex list-disc flex-col gap-1 pl-5">
        {itens.map(({ arquivo, nota }) => (
          <li key={caminhoDo(arquivo)} className="wrap-anywhere">
            {caminhoDo(arquivo)}
            {nota !== undefined && <span className="block text-texto-suave">{nota}</span>}
          </li>
        ))}
      </ul>
    </details>
  );
}

/** Uma extração recusada ou cancelada só volta à fila a pedido. */
const naFila = ({ video }: ItemDaFila) =>
  video.pode_extrair && (video.extracao === null || video.extracao.situacao === "aberta");
const deNovo = ({ video }: ItemDaFila) =>
  video.pode_extrair && (video.extracao?.situacao === "recusada" || video.extracao?.situacao === "cancelada");

function Encontrados({ aberta, lista }: { aberta: Aberta; lista: Lista }) {
  const { t } = useTranslation();
  const prontos = lista.itens.filter(({ video }) => video.extracao?.situacao === "concluida").length;
  const bloqueados = lista.itens.filter(({ video }) => !video.pode_extrair);
  return (
    <div className="flex flex-col gap-1 text-sm">
      <p className="font-medium wrap-anywhere">
        {t("laboratorio.pasta.encontrados", { nome: aberta.nome, n: lista.itens.length })}
      </p>
      <p className="text-texto-suave">{t("laboratorio.pasta.contagem", { novos: lista.novos, prontos })}</p>
      {aberta.ignorados > 0 && (
        <p className="text-texto-suave">{t("laboratorio.importar.ignorados", { n: aberta.ignorados })}</p>
      )}
      <Arquivos
        titulo={t("laboratorio.pasta.bloqueados", { n: bloqueados.length })}
        itens={bloqueados.map(({ arquivo, video }) => ({
          arquivo,
          nota: video.motivos.map((motivo) => t(`laboratorio.motivos.${motivo}`)).join(" "),
        }))}
      />
      <Arquivos
        titulo={t("laboratorio.importar.repetidos", { n: lista.repetidos.length })}
        itens={lista.repetidos.map(({ arquivo, igualA }) => ({
          arquivo,
          nota: t("laboratorio.importar.igual_a", { arquivo: caminhoDo(igualA) }),
        }))}
      />
      <Arquivos
        titulo={t("laboratorio.importar.ilegiveis", { n: lista.ilegiveis.length })}
        itens={lista.ilegiveis.map((arquivo) => ({ arquivo }))}
      />
    </div>
  );
}

/** O endereço sem o modelo só registra (LN9): o aviso vem antes do primeiro passo. */
function SemModelo() {
  const { t } = useTranslation();
  const { config } = useSistema();
  return (
    <div
      role="note"
      className="flex flex-col gap-2 rounded-lg border-2 border-atencao bg-superficie p-4 text-sm sm:p-5"
    >
      <p className="font-bold">
        <Estado tipo="atencao">{t("laboratorio.sem_modelo.titulo")}</Estado>
      </p>
      <p>{t("laboratorio.sem_modelo.texto")}</p>
      {config.ambiente === "dev" && (
        <p>
          {t("laboratorio.sem_modelo.onde")}{" "}
          <a href={ENDERECO_COM_MODELO} className="font-medium underline">
            {ENDERECO_COM_MODELO}
          </a>
        </p>
      )}
    </div>
  );
}

/** Em que passo a pessoa está (LN4). */
function passoDe(etapa: Etapa): 1 | 2 | 3 {
  if (etapa.fase === "confirmar") {
    return 2;
  }
  return abertaEm(etapa) === null && etapa.fase !== "lendo" && etapa.fase !== "registrando" ? 1 : 3;
}

const abertaEm = (etapa: Etapa): Aberta | null => ("aberta" in etapa ? etapa.aberta : null);

/**
 * A pasta dos vídeos (F09, plano de 2026-12-28): escolher uma vez, confirmar uma vez, e o resto anda sozinho — separa
 * os vídeos novos, registra e põe na fila da extração. `aoNomear` diz à página o arquivo de cada vídeo.
 *
 * Sem `visivel`, só o andamento da análise aparece (LN7). O passo 3 é sempre o mesmo elemento: ele tem o vídeo de onde
 * saem os quadros, e trocá-lo pararia a análise.
 */
export function PastaDeTreino({
  aoNomear,
  visivel,
}: {
  aoNomear: (nomes: ReadonlyMap<string, string>) => void;
  visivel: boolean;
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const id = useId();
  const extracao = useExtracao();
  const { comecar } = extracao;
  const entrada = useRef<HTMLInputElement>(null);
  const controle = useRef<AbortController | null>(null);
  const [etapa, setEtapa] = useState<Etapa>({ fase: "escolher" });
  const [guardada, setGuardada] = useState<Pasta | null>(null);
  const [lembrados, setLembrados] = useState(haLembrados);

  useEffect(() => () => controle.current?.abort(), []);

  const falhar = useCallback(
    (erro: unknown, aberta: Aberta | null) => {
      setEtapa({ fase: "falha", mensagem: mensagemErro(t, erro), aberta });
    },
    [t],
  );

  const ler = useCallback(
    async (aberta: Aberta, confirmacao: Confirmacao) => {
      const atual = new AbortController();
      controle.current = atual;
      setEtapa({ fase: "lendo", andamento: { prontos: 0, total: aberta.videos.length, fracao: 0 } });
      const leitura = await lerPasta(
        aberta.videos,
        (andamento) => {
          setEtapa({ fase: "lendo", andamento });
        },
        atual.signal,
      );
      setLembrados(haLembrados());
      if (leitura.parada) {
        setEtapa({ fase: "parada", aberta });
        return;
      }
      try {
        const antes = await procurarRegistrados(cliente, [...new Set(leitura.lidos.map((l) => l.sha256))]);
        const { novos, repetidos } = separar(leitura.lidos, antes);
        const registrados = await registrarVideos(cliente, confirmacao, novos, (feitos) => {
          setEtapa({ fase: "registrando", n: feitos + 1, total: novos.length });
        });
        const itens: ItemDaFila[] = [];
        for (const { arquivo, sha256 } of leitura.lidos) {
          const video = antes.get(sha256) ?? registrados.get(sha256);
          if (video !== undefined && !itens.some((item) => item.video.id === video.id)) {
            itens.push({ arquivo, video });
          }
        }
        aoNomear(new Map(itens.map(({ arquivo, video }) => [video.id, caminhoDo(arquivo)])));
        setEtapa({
          fase: "lista",
          aberta,
          lista: { itens, novos: novos.length, repetidos, ilegiveis: leitura.ilegiveis },
        });
        if (extracao.temModelo && !atual.signal.aborted) {
          comecar(itens.filter(naFila));
        }
      } catch (erro) {
        falhar(erro, aberta);
      } finally {
        void consultas.invalidateQueries({ queryKey: CHAVE_LAB });
      }
    },
    [aoNomear, cliente, comecar, consultas, extracao.temModelo, falhar],
  );

  const conferir = useCallback(
    async (aberta: Aberta) => {
      try {
        const confirmacao = await confirmacaoDe(cliente, aberta.nome);
        if (confirmacao === null) {
          setEtapa({ fase: "confirmar", aberta });
        } else {
          await ler(aberta, confirmacao);
        }
      } catch (erro) {
        falhar(erro, aberta);
      }
    },
    [cliente, falhar, ler],
  );

  const abrir = useCallback(
    async (arquivos: File[], nome: string) => {
      const videos = arquivos.filter(ehVideo);
      if (videos.length === 0) {
        setEtapa({ fase: "vazia" });
        return;
      }
      await conferir({ nome, videos, ignorados: arquivos.length - videos.length });
    },
    [conferir],
  );

  const abrirGuardada = useCallback(
    async (pasta: Pasta) => {
      setEtapa({ fase: "abrindo" });
      let arquivos: File[];
      try {
        arquivos = await arquivosDaPasta(pasta);
      } catch {
        setEtapa({ fase: "falha", mensagem: t("laboratorio.pasta.inacessivel"), aberta: null });
        return;
      }
      await abrir(arquivos, pasta.name);
    },
    [abrir, t],
  );

  // Na volta à página, a pasta lembrada abre sozinha se o navegador ainda permite; senão, espera um clique.
  const iniciada = useRef(false);
  useEffect(() => {
    if (iniciada.current) {
      return;
    }
    iniciada.current = true;
    void (async () => {
      const pasta = await pastaGuardada();
      if (pasta === null) {
        return;
      }
      setGuardada(pasta);
      if (await podeLer(pasta, false)) {
        await abrirGuardada(pasta);
      }
    })();
  }, [abrirGuardada]);

  const escolher = async () => {
    if (!temSeletor()) {
      entrada.current?.click();
      return;
    }
    let pasta: Pasta | null;
    try {
      pasta = await escolherPasta();
    } catch {
      // O navegador recusou o seletor que lembra a pasta; o comum ainda serve.
      entrada.current?.click();
      return;
    }
    if (pasta === null) {
      return;
    }
    setGuardada(pasta);
    await guardarPasta(pasta);
    await abrirGuardada(pasta);
  };

  const procurarDeNovo = async (pasta: Pasta) => {
    if (await podeLer(pasta, true)) {
      await abrirGuardada(pasta);
    } else {
      setEtapa({ fase: "falha", mensagem: t("laboratorio.pasta.inacessivel"), aberta: null });
    }
  };

  const ocupada =
    etapa.fase === "abrindo" || etapa.fase === "lendo" || etapa.fase === "registrando" || andando(extracao.estado);
  const itens = useMemo(() => (etapa.fase === "lista" ? etapa.lista.itens : []), [etapa]);
  const nomes = useMemo(() => new Map(itens.map((i) => [i.video.id, caminhoDo(i.arquivo)])), [itens]);
  const recusados = itens.filter(deNovo);
  const { resultados } = extracao;
  // As poses que já estavam prontas e as que acabaram de ficar, nesta visita.
  const prontos = useMemo(
    () =>
      itens.flatMap(({ arquivo, video }) => {
        const resultado = resultados.get(video.id);
        const feita = resultado?.tipo === "concluida" ? resultado.extracao : video.extracao;
        return video.pode_extrair && feita?.situacao === "concluida" ? [{ arquivo, extracao: feita }] : [];
      }),
    [itens, resultados],
  );

  const acompanhamentos = useAcompanhamentos(prontos.length > 0);
  const feitos = new Map(acompanhamentos.data?.filter(paraRevisar).map((a) => [a.extracao_id, a.sugestoes_em]));
  const revisaveis = prontos.filter(({ extracao: { id: feita } }) => feitos.has(feita));
  const temRevisao = revisaveis.length > 0;
  const marcas = useMarcas(revisaveis.map(({ extracao: { id: feita } }) => feita));
  const assistiuTudo = temRevisao && marcas.data?.every(({ assistido }) => assistido) === true;
  // Muda quando um vídeo entra ou tem os golpes sugeridos de novo: a fila é lida outra vez.
  const versao = revisaveis.map(({ extracao: { id: feita } }) => `${feita}@${feitos.get(feita) ?? ""}`).join();

  const passo = passoDe(etapa);
  const aberta = abertaEm(etapa);
  const analisando = etapa.fase === "lendo" || etapa.fase === "registrando" || extracao.estado.fase !== "parada";

  return (
    <div hidden={!visivel && !analisando} className="flex flex-col gap-4">
      <section aria-labelledby={id} hidden={!visivel} className="flex flex-col gap-4">
        <div className="flex flex-col gap-1">
          <h2 id={id} className="text-lg font-bold">
            {t("laboratorio.caminhos.pasta")}
          </h2>
          <p className="max-w-prose text-sm text-texto-suave">{t("laboratorio.pasta.aviso")}</p>
        </div>
        {!extracao.temModelo && <SemModelo />}
        <Passo
          n={1}
          titulo={t("laboratorio.pasta.passo_escolher")}
          atual={passo === 1}
          situacao={
            aberta !== null && (
              <Estado tipo="sucesso" className="wrap-anywhere">
                {t("laboratorio.pasta.aberta", { nome: aberta.nome, n: aberta.videos.length })}
              </Estado>
            )
          }
          acao={
            !ocupada && (
              <>
                {(guardada !== null || lembrados) && (
                  <Botao
                    type="button"
                    variante="fantasma"
                    onClick={() => {
                      esquecer();
                      setLembrados(false);
                      setGuardada(null);
                      void esquecerPasta();
                    }}
                  >
                    {t("laboratorio.pasta.esquecer")}
                  </Botao>
                )}
                <Botao
                  type="button"
                  variante={guardada === null ? "primaria" : "contorno"}
                  onClick={() => void escolher()}
                >
                  {t(guardada === null ? "laboratorio.pasta.escolher" : "laboratorio.pasta.outra")}
                </Botao>
                {guardada !== null && (
                  <Botao type="button" onClick={() => void procurarDeNovo(guardada)}>
                    {t("laboratorio.pasta.procurar", { nome: guardada.name })}
                  </Botao>
                )}
              </>
            )
          }
        >
          {passo === 1 && <p className="text-sm">{t("laboratorio.pasta.escolher_texto")}</p>}
          {/* O seletor comum, para o navegador que não lembra pastas. */}
          <input
            ref={entrada}
            aria-label={t("laboratorio.importar.pasta")}
            hidden
            type="file"
            multiple
            webkitdirectory=""
            onChange={(evento) => {
              const arquivos = [...(evento.currentTarget.files ?? [])];
              // Limpo, o campo aceita a mesma pasta de novo.
              evento.currentTarget.value = "";
              const primeiro = arquivos.at(0);
              if (primeiro !== undefined) {
                setGuardada(null);
                void esquecerPasta();
                void abrir(arquivos, caminhoDo(primeiro).split("/")[0] ?? primeiro.name);
              }
            }}
          />
          {etapa.fase === "abrindo" && (
            <p role="status" className="text-sm">
              <Estado tipo="processamento">{t("laboratorio.pasta.abrindo")}</Estado>
            </p>
          )}
          {etapa.fase === "vazia" && (
            <p role="status" className="text-sm">
              <Estado tipo="atencao">{t("laboratorio.pasta.vazia")}</Estado>
            </p>
          )}
          {etapa.fase === "falha" && etapa.aberta === null && <Alerta>{etapa.mensagem}</Alerta>}
        </Passo>
        <Passo
          n={2}
          titulo={t("laboratorio.pasta.passo_confirmar")}
          atual={passo === 2}
          motivo={passo === 1 ? t("laboratorio.pasta.confirmar_antes") : undefined}
          situacao={
            passo === 2 ? (
              <Estado tipo="atencao">{t("laboratorio.pasta.falta_confirmar")}</Estado>
            ) : (
              passo === 3 &&
              etapa.fase !== "falha" && <Estado tipo="sucesso">{t("laboratorio.pasta.confirmada")}</Estado>
            )
          }
        >
          {etapa.fase === "confirmar" && (
            <ConfirmarPasta
              key={etapa.aberta.nome}
              aberta={etapa.aberta}
              aoConfirmar={async () => {
                const { aberta: confirmada } = etapa;
                const confirmacao = await confirmarPasta(cliente, confirmada.nome);
                // A confirmação termina aqui; a leitura tem o próprio andamento.
                void ler(confirmada, confirmacao);
              }}
            />
          )}
          <Autorizacoes />
        </Passo>
      </section>
      <Passo
        n={visivel ? 3 : undefined}
        titulo={t(visivel ? "laboratorio.pasta.passo_analisar" : "laboratorio.pasta.analise")}
        atual={visivel && passo === 3 && (ocupada || prontos.length === 0)}
        motivo={visivel && passo !== 3 && !analisando ? t("laboratorio.pasta.analisar_antes") : undefined}
        situacao={!extracao.temModelo && <Estado tipo="atencao">{t("laboratorio.sem_modelo.curto")}</Estado>}
      >
        {etapa.fase === "lendo" && (
          <div className="flex max-w-md flex-col gap-2">
            <p role="status" className="text-sm">
              <Estado tipo="processamento">
                {t("laboratorio.importar.lendo", {
                  n: Math.min(etapa.andamento.prontos + 1, etapa.andamento.total),
                  total: etapa.andamento.total,
                })}
              </Estado>
            </p>
            <progress
              aria-label={t("laboratorio.pasta.titulo")}
              className={PROGRESSO}
              max={100}
              value={Math.floor(etapa.andamento.fracao * 100)}
            />
            <div>
              <Botao type="button" variante="contorno" onClick={() => controle.current?.abort()}>
                {t("laboratorio.importar.parar")}
              </Botao>
            </div>
          </div>
        )}
        {etapa.fase === "registrando" && (
          <p role="status" className="text-sm">
            <Estado tipo="processamento">
              {t("laboratorio.importar.registrando", { n: etapa.n, total: etapa.total })}
            </Estado>
          </p>
        )}
        {etapa.fase === "falha" && etapa.aberta !== null && <Alerta>{etapa.mensagem}</Alerta>}
        {etapa.fase === "parada" && (
          <p className="text-sm">
            <Estado tipo="atencao">{t("laboratorio.pasta.parada")}</Estado>
          </p>
        )}
        {(etapa.fase === "parada" || etapa.fase === "falha") && etapa.aberta !== null && (
          <div>
            <Botao
              type="button"
              variante="contorno"
              onClick={() => {
                if (etapa.aberta !== null) {
                  void conferir(etapa.aberta);
                }
              }}
            >
              {t("laboratorio.importar.continuar")}
            </Botao>
          </div>
        )}
        {etapa.fase === "lista" && <Encontrados aberta={etapa.aberta} lista={etapa.lista} />}
        <Fila extracao={extracao} nomes={nomes} />
        {recusados.length > 0 && extracao.temModelo && !ocupada && (
          <div className="flex flex-col items-start gap-1 text-sm">
            <p>{t("laboratorio.pasta.recusados", { n: recusados.length })}</p>
            <Botao
              type="button"
              variante="contorno"
              tamanho="pequeno"
              onClick={() => {
                comecar(recusados);
              }}
            >
              {t("laboratorio.pasta.tentar")}
            </Botao>
          </div>
        )}
      </Passo>
      <div hidden={!visivel}>
        <Passo
          n={4}
          titulo={t("laboratorio.lutadores.titulo")}
          atual={passo === 3 && !ocupada && prontos.length > 0 && !temRevisao}
          motivo={prontos.length === 0 ? t("laboratorio.lutadores.antes") : undefined}
        >
          {prontos.length > 0 && <Lutadores videos={prontos} />}
        </Passo>
      </div>
      <div hidden={!visivel}>
        <Passo
          n={5}
          titulo={t("laboratorio.luta.titulo")}
          atual={passo === 3 && !ocupada && temRevisao && !assistiuTudo}
          motivo={temRevisao ? undefined : t("laboratorio.curadoria.antes")}
        >
          {temRevisao && (
            <MarcarGolpes videos={revisaveis} acompanhamentos={acompanhamentos.data ?? []} visivel={visivel} />
          )}
        </Passo>
      </div>
      <div hidden={!visivel}>
        <Passo
          n={6}
          titulo={t("laboratorio.curadoria.titulo")}
          motivo={temRevisao ? undefined : t("laboratorio.curadoria.antes")}
        >
          {temRevisao && <Curadoria key={versao} videos={revisaveis} versao={versao} visivel={visivel} />}
        </Passo>
      </div>
    </div>
  );
}
