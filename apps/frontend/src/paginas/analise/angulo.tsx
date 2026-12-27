import { Botao } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { enviarPoses, pedirAnalise, sha256DoArquivo } from "../../analise/envio";
import { ErroFonte, fonteDoVideo } from "../../analise/fonte-video";
import { Cancelado, processar, type Andamento } from "../../analise/processar";
import { abrirSocket, acompanharTarefa, type SocketLike } from "../../analise/tarefa";
import { mensagemErro } from "../../erros";
import { SituacaoMotor } from "../../motor/situacao";
import { useMotor } from "../../motor/use-motor";
import { useNumeros } from "../../numeros";
import { AvisoJanelaNoVideo } from "./janela";

type Etapa =
  | { fase: "escolher" }
  | { fase: "conferindo" }
  | { fase: "processando"; andamento: Andamento | null }
  | { fase: "enviando" }
  | { fase: "analisando"; tarefaId: string; progresso: number; total: number | null }
  | { fase: "concluida" }
  | { fase: "falha"; mensagem: string };

const detalheDe = (erro: unknown) => (erro instanceof Error ? erro.message : String(erro));

interface Props {
  dojoId: string;
  sessaoId: string;
  videoId: string;
  numero: number;
  /** SHA-256 do vídeo enviado: o arquivo escolhido tem de ser o mesmo (A1). */
  sha256: string;
  /** O arquivo do ângulo que acabou de ser enviado (A4): não precisa escolher nem conferir de novo. */
  arquivoInicial: File | null;
  /** A sessão foi atualizada com a análise nova; a grade fecha o painel. */
  aoConcluir: () => void;
  aoFechar: () => void;
}

/**
 * Análise de um ângulo da luta (F08-04b, #217; decisões A1 a A4): a pessoa escolhe de novo o arquivo do vídeo enviado,
 * conferido pelo SHA-256; a pose roda neste navegador, com o mesmo processamento da nova análise; os pontos vão para a
 * API ligados ao vídeo, e a análise é pedida e acompanhada como as outras. Nada muda no modelo nem nas regras.
 */
export function AnalisarAngulo({
  dojoId,
  sessaoId,
  videoId,
  numero,
  sha256,
  arquivoInicial,
  aoConcluir,
  aoFechar,
}: Props) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  const { cliente, config } = useSistema();
  const consultas = useQueryClient();
  const motor = useMotor(config.modelo);
  const idArquivo = useId();
  const video = useRef<HTMLVideoElement>(null);
  const controle = useRef<AbortController | null>(null);
  const chave = useRef(crypto.randomUUID());
  const [arquivo, setArquivo] = useState<File | null>(arquivoInicial);
  const [etapa, setEtapa] = useState<Etapa>({ fase: "escolher" });
  const tarefaId = etapa.fase === "analisando" ? etapa.tarefaId : null;

  useEffect(
    () => () => {
      controle.current?.abort();
    },
    [],
  );

  // Acompanha a tarefa pelo WebSocket, com consulta de reserva, como na nova análise (DD10).
  useEffect(() => {
    if (tarefaId === null) {
      return;
    }
    let vivo = true;
    const parar = acompanharTarefa({
      dojoId,
      tarefaId,
      abrir: (): SocketLike => abrirSocket(),
      consultar: () =>
        exigir(
          cliente.GET("/api/v1/dojos/{dojo_id}/tarefas/{tarefa_id}", {
            params: { path: { dojo_id: dojoId, tarefa_id: tarefaId } },
          }),
        ),
      aoMudar: (tarefa) => {
        if (!vivo) {
          return;
        }
        if (tarefa.situacao === "concluida") {
          setEtapa({ fase: "concluida" });
          void consultas.invalidateQueries({ queryKey: ["sessao", dojoId, sessaoId] }).then(aoConcluir);
        } else if (tarefa.situacao === "falhou") {
          const codigo = tarefa.erro ?? "erro-interno";
          setEtapa({
            fase: "falha",
            mensagem: t(`analise.erros_tarefa.${codigo}`, { defaultValue: t("analise.erros_tarefa.generico") }),
          });
        } else if (tarefa.situacao === "cancelada") {
          setEtapa({ fase: "falha", mensagem: t("analise.cancelada") });
        } else {
          setEtapa({ fase: "analisando", tarefaId, progresso: tarefa.progresso, total: tarefa.total });
        }
      },
      aoFalhar: (erro) => {
        if (vivo) {
          setEtapa({ fase: "falha", mensagem: mensagemErro(t, erro) });
        }
      },
    });
    return () => {
      vivo = false;
      parar();
    };
    // A tarefa é acompanhada uma vez por id.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tarefaId, dojoId, cliente]);

  const analisar = async () => {
    const elemento = video.current;
    const clienteMotor = motor.cliente.current;
    if (arquivo === null || elemento === null || clienteMotor === null) {
      return;
    }
    const meu = new AbortController();
    controle.current = meu;
    let processando = false;
    try {
      if (arquivo !== arquivoInicial) {
        setEtapa({ fase: "conferindo" });
        if ((await sha256DoArquivo(arquivo)) !== sha256) {
          setEtapa({ fase: "falha", mensagem: t("resultado.angulo.outro_arquivo") });
          return;
        }
      }
      setEtapa({ fase: "processando", andamento: null });
      processando = true;
      const endereco = URL.createObjectURL(arquivo);
      let quadros;
      try {
        const fonte = await fonteDoVideo(elemento, endereco);
        const resultado = await processar(fonte, (pedido) => clienteMotor.infer(pedido), {
          sourceId: `video-${videoId}`,
          sinal: meu.signal,
          aoAndar: (andamento) => {
            setEtapa({ fase: "processando", andamento });
          },
        });
        quadros = resultado.quadros;
      } finally {
        URL.revokeObjectURL(endereco);
      }
      if (quadros.length === 0) {
        setEtapa({ fase: "falha", mensagem: t("analise.fonte.sem-quadros") });
        return;
      }
      processando = false;
      setEtapa({ fase: "enviando" });
      const poseId = await enviarPoses(cliente, dojoId, sessaoId, quadros, videoId);
      const tarefa = await pedirAnalise(cliente, dojoId, sessaoId, poseId, chave.current);
      setEtapa({ fase: "analisando", tarefaId: tarefa.id, progresso: tarefa.progresso, total: tarefa.total });
    } catch (erro) {
      if (erro instanceof Cancelado) {
        setEtapa({ fase: "escolher" });
      } else if (erro instanceof ErroFonte) {
        setEtapa({ fase: "falha", mensagem: t(`analise.fonte.${erro.motivo}`) });
      } else if (processando) {
        setEtapa({ fase: "falha", mensagem: `${t("analise.falha_processamento")} ${detalheDe(erro)}` });
      } else {
        setEtapa({ fase: "falha", mensagem: mensagemErro(t, erro) });
      }
    } finally {
      controle.current = null;
    }
  };

  const ocupado =
    etapa.fase === "conferindo" ||
    etapa.fase === "processando" ||
    etapa.fase === "enviando" ||
    etapa.fase === "analisando";
  const ocupadoMotor = motor.estado.fase === "baixando" || motor.estado.fase === "abrindo";

  return (
    <fieldset className="flex flex-col gap-2 rounded-md border border-borda p-3 text-sm">
      <legend className="px-1 font-medium">{t("resultado.angulo.titulo", { n: numero })}</legend>
      {config.modelo === undefined ? (
        <p role="alert">{t("motor.indisponivel.titulo")}</p>
      ) : (
        <>
          <p className="text-texto-suave">{t("resultado.angulo.texto")}</p>
          {motor.estado.fase !== "pronto" && (
            <div>
              <Botao type="button" disabled={ocupadoMotor} onClick={() => void motor.preparar()}>
                {motor.estado.fase === "falha" ? t("motor.tentar") : t("motor.preparar")}
              </Botao>
            </div>
          )}
          <SituacaoMotor estado={motor.estado} />
          {arquivoInicial === null && (
            <>
              <label htmlFor={idArquivo}>{t("resultado.angulo.arquivo")}</label>
              <input
                id={idArquivo}
                type="file"
                accept="video/mp4,video/webm"
                disabled={ocupado}
                onChange={(evento) => {
                  setArquivo(evento.currentTarget.files?.[0] ?? null);
                  setEtapa({ fase: "escolher" });
                }}
              />
            </>
          )}
          {/* O vídeo é lido aqui, escondido, quadro a quadro. */}
          <video ref={video} className="hidden" muted playsInline aria-hidden="true" />
          {etapa.fase === "conferindo" && <p role="status">{t("resultado.angulo.conferindo")}</p>}
          {etapa.fase === "processando" && (
            <p role="status">
              {etapa.andamento === null || etapa.andamento.duracaoMs === null
                ? t("analise.andamento_sem_duracao", { tempo: decimal((etapa.andamento?.tempoMs ?? 0) / 1000, 1) })
                : t("analise.andamento", {
                    tempo: decimal(etapa.andamento.tempoMs / 1000, 1),
                    duracao: decimal(etapa.andamento.duracaoMs / 1000, 1),
                  })}
            </p>
          )}
          {etapa.fase === "processando" && <AvisoJanelaNoVideo />}
          {etapa.fase === "enviando" && <p role="status">{t("analise.passos.poses")}</p>}
          {etapa.fase === "analisando" && (
            <p role="status">
              {etapa.total === null
                ? t("analise.tarefa.executando")
                : t("analise.tarefa.progresso", { progresso: etapa.progresso, total: etapa.total })}
            </p>
          )}
          {etapa.fase === "concluida" && <p role="status">{t("analise.tarefa.concluida")}</p>}
          {etapa.fase === "falha" && <p role="alert">{etapa.mensagem}</p>}
          <div className="flex flex-wrap gap-2">
            <Botao
              type="button"
              disabled={motor.estado.fase !== "pronto" || arquivo === null || ocupado}
              onClick={() => void analisar()}
            >
              {t("resultado.angulo.analisar")}
            </Botao>
            {etapa.fase === "processando" && (
              <Botao type="button" variante="contorno" onClick={() => controle.current?.abort()}>
                {t("analise.cancelar")}
              </Botao>
            )}
            {!ocupado && (
              <Botao type="button" variante="contorno" onClick={aoFechar}>
                {t("resultado.angulo.fechar")}
              </Botao>
            )}
          </div>
        </>
      )}
    </fieldset>
  );
}
