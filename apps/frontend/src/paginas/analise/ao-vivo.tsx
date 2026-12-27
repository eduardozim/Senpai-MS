import { Botao } from "@senpai/ui";
import type { EngineEvent } from "@senpai/browser-engine";
import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useId, useRef, useState, type ChangeEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router";

import { ErroApi, exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import type { ModeloConfig } from "../../config";
import { Alerta, Campo } from "../../componentes/campo";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { mensagemErro } from "../../erros";
import {
  abrirMotores,
  criarCamera,
  motorDaCamera,
  type Camera,
  type MedidasDaCamera,
  type Vaga,
} from "../../analise/ao-vivo";
import {
  abrirCamera,
  capturaComJanelaEscondida,
  capturar,
  ErroCamera,
  fecharCamera,
  gravar,
  listarCameras,
  medidasDa,
  tipoDeGravacao,
  type CameraDisponivel,
  type Gravacao,
} from "../../analise/camera";
import {
  CAMINHO_APP,
  montarEndereco,
  pareceEndereco,
  PORTA_APP,
  separarEndereco,
  type CamposRtsp,
  type FalhaRtsp,
} from "../../analise/endereco-rtsp";
import {
  criarSessao,
  declararVideo,
  pedirAnalise,
  subirVideo,
  type Lado,
  type Tarefa,
  type VideoDeclarado,
} from "../../analise/envio";
import { useJanelaEscondida } from "../../analise/janela";
import { reconectar } from "../../analise/reconexao";
import { abrirSocket, acompanharTarefa, encerrada, type SocketLike } from "../../analise/tarefa";
import {
  criarTransmissao,
  enderecoTransmissao,
  ErroTransmissao,
  type EstadoTransmissao,
  type SocketVivo,
  type Transmissao,
} from "../../analise/transmissao";
import { ErroWhep, lerWhep, type LeituraWhep } from "../../analise/whep";
import { baixarModelo, ErroModelo } from "../../motor/modelo";
import { abrirMotor, falhaDaAbertura, type MotorAberto } from "../../motor/motor";
import { SituacaoMotor } from "../../motor/situacao";
import type { EstadoMotor } from "../../motor/use-motor";
import { criarWorker } from "../../motor/worker";
import { useNumeros } from "../../numeros";
import { useDojo } from "../dojo/layout";
import { caminhoResultado } from "./caminhos";
import { SeusCelulares, useCelulares, type Celular } from "./celulares";
import { EscolherLado } from "./lado";

/** Até 4 câmeras por luta (o limite de transmissões abertas por sessão, F08-06a). */
export const CAMERAS_MAXIMAS = 4;

/** Prefixo do identificador das fontes RTSP pelo gateway (F08-08c, #237), para separá-las das câmeras do navegador. */
const PREFIXO_RTSP = "rtsp-";
const ehRtsp = (id: string) => id.startsWith(PREFIXO_RTSP);
/** O celular da conta (F08-08g, #258) é uma fonte RTSP que o servidor já conhece: no lugar do endereço, vai o id. */
const PREFIXO_CELULAR = `${PREFIXO_RTSP}conta-`;
const celularDe = (id: string) => (id.startsWith(PREFIXO_CELULAR) ? id.slice(PREFIXO_CELULAR.length) : null);
/** Espera do primeiro vídeo em cada tentativa de reconexão (RC9); na primeira conexão, vale a do `lerWhep`. */
const ESPERA_RECONEXAO_MS = 10_000;

type TransmissaoSaida = components["schemas"]["TransmissaoSaida"];
type Metricas = TransmissaoSaida["metricas"];

type Passo = "video" | "poses" | "envio_video" | "analise";

interface Painel {
  estado: EstadoTransmissao | null;
  medidas: MedidasDaCamera | null;
  metricas: Metricas | null;
  passo: Passo | null;
  tarefa: Tarefa | null;
  avisos: string[];
  /**
   * Fonte RTSP: `sem` é a falta de vídeo há pouco (#247); `reconectando`, as novas tentativas (#253); `perdido` é
   * definitivo nesta luta.
   */
  sinal: "ok" | "sem" | "reconectando" | "perdido";
  erro: string | null;
}

const PAINEL_VAZIO: Painel = {
  estado: null,
  medidas: null,
  metricas: null,
  passo: null,
  tarefa: null,
  avisos: [],
  sinal: "ok",
  erro: null,
};

interface Ativa {
  camera: CameraDisponivel;
  fluxo: MediaStream;
  transmissaoId: string;
  transmissao: Transmissao;
  captura: Camera;
  gravacao: Gravacao | null;
}

const TEXTO_DO_SINAL = {
  sem: "ao_vivo.rtsp.sem_sinal",
  reconectando: "ao_vivo.rtsp.reconectando",
  perdido: "ao_vivo.rtsp.perdida",
} as const;

type Etapa =
  | { fase: "preparar" }
  | { fase: "iniciando" }
  | { fase: "ao-vivo"; sessaoId: string }
  | { fase: "encerrando"; sessaoId: string }
  | { fase: "analisando"; sessaoId: string }
  | { fase: "concluida" }
  | { fase: "cancelando" }
  | { fase: "cancelada" }
  | { fase: "falha"; mensagem: string; detalhe: string | null };

const agora = () => performance.now();

const detalheDe = (erro: unknown) => (erro instanceof Error ? erro.message : String(erro));

/** Confirmação do navegador ao fechar ou recarregar a aba com a luta em andamento (V7). */
function useAvisoAoSair(ativo: boolean) {
  useEffect(() => {
    if (!ativo) {
      return;
    }
    const avisar = (evento: BeforeUnloadEvent) => {
      evento.preventDefault();
    };
    window.addEventListener("beforeunload", avisar);
    return () => {
      window.removeEventListener("beforeunload", avisar);
    };
  }, [ativo]);
}

/** Prévia de uma câmera; o mesmo elemento é usado na captura. */
function PreviaCamera({
  rotulo,
  fluxo,
  registrar,
}: {
  rotulo: string;
  fluxo: MediaStream;
  registrar: (elemento: HTMLVideoElement | null) => void;
}) {
  const { t } = useTranslation();
  const elemento = useRef<HTMLVideoElement | null>(null);
  useEffect(() => {
    const video = elemento.current;
    if (video !== null && video.srcObject !== fluxo) {
      video.srcObject = fluxo;
      video.play().catch(() => undefined);
    }
  }, [fluxo]);
  return (
    <video
      ref={(video) => {
        elemento.current = video;
        registrar(video);
      }}
      muted
      playsInline
      aria-label={t("ao_vivo.previa", { camera: rotulo })}
      className="aspect-video w-full rounded-md bg-black object-contain"
    />
  );
}

function CartaoCamera({
  numero,
  camera,
  painel,
  fluxo,
  registrar,
  rtsp = false,
}: {
  numero: number;
  camera: CameraDisponivel;
  painel: Painel;
  fluxo: MediaStream | undefined;
  registrar: (elemento: HTMLVideoElement | null) => void;
  /** Fonte RTSP pelo gateway: sem prévia antes de começar e com o aviso de vídeo sem criptografia (W2 e W7). */
  rtsp?: boolean;
}) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  const { estado, medidas, metricas, tarefa } = painel;
  // Sem vídeo, o aviso do sinal é que vale; com vídeo, o da imagem que mudou de tamanho (#264).
  const avisoDeSinal =
    painel.sinal !== "ok"
      ? t(TEXTO_DO_SINAL[painel.sinal])
      : medidas?.tamanhoMudou === true
        ? t("ao_vivo.tamanho_mudou")
        : null;
  return (
    <section
      aria-label={t("ao_vivo.camera", { n: numero, camera: camera.rotulo })}
      className="flex flex-col gap-2 rounded-md border border-borda p-3"
    >
      <h3 className="font-medium">{t("ao_vivo.camera", { n: numero, camera: camera.rotulo })}</h3>
      {fluxo !== undefined && (
        <div className="relative">
          <PreviaCamera rotulo={camera.rotulo} fluxo={fluxo} registrar={registrar} />
          {/* Sobre a imagem congelada, que é para onde a pessoa olha (#247). */}
          {avisoDeSinal !== null && (
            <p
              role="alert"
              className="absolute inset-x-0 top-0 rounded-t-md bg-black/80 p-3 text-center text-base font-medium text-white"
            >
              {avisoDeSinal}
            </p>
          )}
        </div>
      )}
      {fluxo === undefined && avisoDeSinal !== null && (
        <p role="note" className="text-sm font-medium">
          {avisoDeSinal}
        </p>
      )}
      {rtsp && fluxo === undefined && <p className="text-sm text-texto-suave">{t("ao_vivo.rtsp.ao_comecar")}</p>}
      {rtsp && (
        <p role="note" className="text-sm">
          {t("ao_vivo.rtsp.sem_criptografia")}
        </p>
      )}
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
        {estado !== null && (
          <>
            <dt className="font-medium">{t("ao_vivo.situacao")}</dt>
            <dd role="status">{t(`ao_vivo.fases.${estado.fase}`)}</dd>
            <dt className="font-medium">{t("ao_vivo.aceitos")}</dt>
            <dd>{t("ao_vivo.aceitos_valor", { aceitos: estado.aceitos, pendentes: estado.pendentes })}</dd>
            <dt className="font-medium">{t("ao_vivo.perdas")}</dt>
            <dd>
              {t("ao_vivo.perdas_valor", {
                descartados: estado.descartados,
                pulados: estado.pulados,
                reconexoes: estado.reconexoes,
              })}
            </dd>
          </>
        )}
        {medidas !== null && (
          <>
            <dt className="font-medium">{t("ao_vivo.fps")}</dt>
            <dd>{medidas.fps === null ? t("ao_vivo.sem_medida") : decimal(medidas.fps, 1)}</dd>
            <dt className="font-medium">{t("motor.modo")}</dt>
            <dd>{medidas.modo === null ? t("ao_vivo.sem_medida") : t(`motor.modos.${medidas.modo}`)}</dd>
          </>
        )}
        {metricas !== null && (
          <>
            <dt className="font-medium">{t("ao_vivo.latencia")}</dt>
            <dd>
              {metricas.latencia_p50_ms === null || metricas.latencia_p95_ms === null
                ? t("ao_vivo.sem_medida")
                : t("ao_vivo.latencia_valor", {
                    p50: decimal(metricas.latencia_p50_ms, 0),
                    p95: decimal(metricas.latencia_p95_ms, 0),
                  })}
            </dd>
            <dt className="font-medium">{t("ao_vivo.fps_servidor")}</dt>
            <dd>{metricas.fps === null ? t("ao_vivo.sem_medida") : decimal(metricas.fps, 1)}</dd>
          </>
        )}
      </dl>
      {painel.passo !== null && tarefa === null && painel.erro === null && (
        <p role="status" className="text-sm">
          {t(`ao_vivo.passos.${painel.passo}`)}
        </p>
      )}
      {tarefa !== null && (
        <p role="status" className="text-sm">
          {t(`analise.tarefa.${tarefa.situacao}`)}
        </p>
      )}
      {painel.avisos.map((aviso) => (
        <p key={aviso} role="note" className="text-sm text-texto-suave">
          {aviso}
        </p>
      ))}
      {painel.erro !== null && (
        <p role="alert" className="text-sm font-medium">
          {painel.erro}
        </p>
      )}
    </section>
  );
}

/** Gravação opcional de cada câmera (V6), com a declaração sobre terceiros vigente. */
function OpcaoGravacao({
  comGravacao,
  setComGravacao,
  setDeclaracao,
}: {
  comGravacao: boolean;
  setComGravacao: (valor: boolean) => void;
  setDeclaracao: (versao: string | null) => void;
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const idGravar = useId();
  const idDeclaracao = useId();
  const termos = useQuery({
    queryKey: ["termos"],
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/termos", { signal })),
    enabled: comGravacao,
  });
  const terceiros = termos.data?.find((termo) => termo.chave === "terceiros" && termo.publico === "titular");
  const disponivel = tipoDeGravacao() !== null;

  return (
    <fieldset className="flex flex-col gap-2 rounded-md border border-borda p-3">
      <legend className="px-1 text-sm font-medium">{t("ao_vivo.gravacao.titulo")}</legend>
      <p className="text-sm text-texto-suave">{t("ao_vivo.gravacao.texto")}</p>
      {!disponivel ? (
        <p className="text-sm">{t("ao_vivo.gravacao.indisponivel")}</p>
      ) : (
        <div className="flex items-center gap-2">
          <input
            id={idGravar}
            type="checkbox"
            checked={comGravacao}
            onChange={(evento) => {
              setComGravacao(evento.target.checked);
              setDeclaracao(null);
            }}
          />
          <label htmlFor={idGravar} className="text-sm">
            {t("ao_vivo.gravacao.gravar")}
          </label>
        </div>
      )}
      {!comGravacao && (
        <p role="note" className="text-sm">
          {t("ao_vivo.gravacao.sem_video")}
        </p>
      )}
      {comGravacao && disponivel && (
        <>
          {termos.isPending ? (
            <Carregando />
          ) : termos.isError || terceiros === undefined ? (
            <FalhaAoCarregar erro={termos.error} tentar={() => void termos.refetch()} />
          ) : (
            <div className="flex flex-col gap-2 text-sm">
              {terceiros.rascunho && <p className="text-texto-suave">{t("conta.consentimentos.rascunho")}</p>}
              <p className="font-medium">{terceiros.titulo}</p>
              <p className="whitespace-pre-line">{terceiros.texto}</p>
              <div className="flex items-center gap-2">
                <input
                  id={idDeclaracao}
                  type="checkbox"
                  onChange={(evento) => {
                    setDeclaracao(evento.target.checked ? terceiros.versao : null);
                  }}
                />
                <label htmlFor={idDeclaracao}>{t("analise.video.declaro", { versao: terceiros.versao })}</label>
              </div>
            </div>
          )}
        </>
      )}
    </fieldset>
  );
}

const CAMPOS_VAZIOS: CamposRtsp = { ip: "", porta: PORTA_APP, caminho: CAMINHO_APP, usuario: "", senha: "" };

/**
 * Conexão direta com um celular (app SenpAI Camera) ou uma câmera IP (F08-08c, #237; F08-08e, #244; P5 a P8). Os
 * dados ficam só nos campos até a câmera ser adicionada; depois, só na memória da tela, até o começo da luta. Um
 * endereço inteiro, colado em qualquer campo, é separado neles.
 */
function AdicionarFonteRtsp({
  desabilitado,
  aoAdicionar,
}: {
  desabilitado: boolean;
  aoAdicionar: (endereco: string, nome: string) => void;
}) {
  const { t } = useTranslation();
  const [nome, setNome] = useState("");
  const [campos, setCampos] = useState(CAMPOS_VAZIOS);
  const [falha, setFalha] = useState<FalhaRtsp | null>(null);

  const preencher = (separados: CamposRtsp) => {
    setCampos(separados);
    setFalha(null);
  };
  const campo = (chave: keyof CamposRtsp) => ({
    rotulo: t(`ao_vivo.rtsp.campos.${chave}`),
    autoComplete: "off",
    autoCapitalize: "none",
    spellCheck: false,
    disabled: desabilitado,
    value: campos[chave],
    onChange: (evento: ChangeEvent<HTMLInputElement>) => {
      const { value } = evento.target;
      setCampos((atual) => ({ ...atual, [chave]: value }));
    },
  });

  return (
    <form
      className="flex flex-col gap-3 rounded-md border border-borda p-3"
      onPaste={(evento) => {
        const texto = evento.clipboardData.getData("text");
        const separados = pareceEndereco(texto) ? separarEndereco(texto) : null;
        if (separados !== null) {
          evento.preventDefault();
          preencher(separados);
        }
      }}
      onSubmit={(evento) => {
        evento.preventDefault();
        // O endereço inteiro digitado no campo do IP: separa e deixa a pessoa conferir antes de adicionar.
        const separados = pareceEndereco(campos.ip) ? separarEndereco(campos.ip) : null;
        if (separados !== null) {
          preencher(separados);
          return;
        }
        const montado = montarEndereco(campos);
        if ("falha" in montado) {
          setFalha(montado.falha);
          return;
        }
        setNome("");
        setCampos(CAMPOS_VAZIOS);
        setFalha(null);
        aoAdicionar(montado.endereco, nome.trim());
      }}
    >
      <h3 className="font-medium">{t("ao_vivo.rtsp.titulo")}</h3>
      <p className="text-sm text-texto-suave">{t("ao_vivo.rtsp.texto")}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <Campo
          rotulo={t("ao_vivo.rtsp.campos.nome")}
          autoComplete="off"
          maxLength={40}
          disabled={desabilitado}
          value={nome}
          onChange={(evento) => {
            setNome(evento.target.value);
          }}
        />
        <Campo {...campo("ip")} inputMode="url" />
        <Campo {...campo("porta")} inputMode="numeric" />
        <Campo {...campo("caminho")} />
        <Campo {...campo("usuario")} />
        <Campo {...campo("senha")} />
      </div>
      <p className="text-sm text-texto-suave">{t("ao_vivo.rtsp.dica_porta")}</p>
      <p className="text-sm text-texto-suave">{t("ao_vivo.rtsp.dica_acesso")}</p>
      <Alerta>{falha === null ? null : t(`ao_vivo.rtsp.falhas.${falha}`)}</Alerta>
      <p role="note" className="text-sm">
        {t("ao_vivo.rtsp.sem_criptografia")}
      </p>
      <div>
        <Botao type="submit" disabled={desabilitado || campos.ip.trim() === ""}>
          {t("ao_vivo.rtsp.adicionar")}
        </Botao>
      </div>
    </form>
  );
}

function Fluxo({ modelo }: { modelo: ModeloConfig }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const { dojo } = useDojo();
  const navegar = useNavigate();

  const [cameras, setCameras] = useState<CameraDisponivel[] | null>(null);
  const [fontes, setFontes] = useState<CameraDisponivel[]>([]);
  const [celularesMarcados, setCelularesMarcados] = useState<{ id: string; nome: string }[]>([]);
  const [erroCameras, setErroCameras] = useState<string | null>(null);
  const [procurando, setProcurando] = useState(false);
  const [escolhidas, setEscolhidas] = useState<string[]>([]);
  const [fluxos, setFluxos] = useState<Record<string, MediaStream>>({});
  const [motor, setMotor] = useState<EstadoMotor>({ fase: "parado" });
  const [abertos, setAbertos] = useState<{ motores: number; falhas: string[] } | null>(null);
  const [lado, setLado] = useState<Lado | null>(null);
  const [comGravacao, setComGravacao] = useState(false);
  const [declaracao, setDeclaracao] = useState<string | null>(null);
  const [etapa, setEtapa] = useState<Etapa>({ fase: "preparar" });
  const [paineis, setPaineis] = useState<Record<string, Painel>>({});
  const [confirmarCancelamento, setConfirmarCancelamento] = useState(false);

  const bytes = useRef<ArrayBuffer | null>(null);
  const motores = useRef<MotorAberto[]>([]);
  const geracao = useRef(0);
  const videos = useRef(new Map<string, HTMLVideoElement>());
  const ativas = useRef<Ativa[]>([]);
  const fluxosAbertos = useRef(new Map<string, MediaStream>());
  const tarefas = useRef<{ cameraId: string; tarefa: Tarefa }[]>([]);
  const capturas = useRef(new Map<string, () => void>());
  // Fontes RTSP (W1 a W3): o endereço só até o começo; a leitura WHEP enquanto a luta dura.
  const enderecos = useRef(new Map<string, string>());
  const leituras = useRef(new Map<string, LeituraWhep>());
  /** O endereço de cada fonte no gateway (não o da câmera), para reconectar: a renovação só devolve o token. */
  const enderecosWhep = useRef(new Map<string, string>());
  const numeroFonte = useRef(0);
  // Reconexão das fontes RTSP (#253): como cancelar a de cada câmera, se a luta já começou e quem caiu antes disso.
  const reconexoes = useRef(new Map<string, () => void>());
  const lutaNoAr = useRef(false);
  const caidasNoInicio = useRef(new Set<string>());

  const pararCaptura = useCallback((id: string) => {
    capturas.current.get(id)?.();
    capturas.current.delete(id);
  }, []);

  const atualizar = useCallback((id: string, mudanca: Partial<Painel> | ((p: Painel) => Partial<Painel>)) => {
    setPaineis((atual) => {
      const anterior = atual[id] ?? PAINEL_VAZIO;
      const parte = typeof mudanca === "function" ? mudanca(anterior) : mudanca;
      return { ...atual, [id]: { ...anterior, ...parte } };
    });
  }, []);
  const avisar = useCallback(
    (id: string, aviso: string) => {
      atualizar(id, (p) => ({ avisos: p.avisos.includes(aviso) ? p.avisos : [...p.avisos, aviso] }));
    },
    [atualizar],
  );

  const celulares = useCelulares(etapa.fase === "preparar", celularesMarcados);

  /** Desiste das reconexões em curso; as câmeras ficam como perdidas. */
  const cancelarReconexoes = useCallback(() => {
    lutaNoAr.current = false;
    caidasNoInicio.current.clear();
    for (const [id, cancelarUma] of reconexoes.current) {
      cancelarUma();
      atualizar(id, { sinal: "perdido" });
    }
    reconexoes.current.clear();
  }, [atualizar]);

  const fecharMotores = useCallback(() => {
    geracao.current += 1;
    const atuais = motores.current;
    motores.current = [];
    for (const m of atuais) {
      void m.cliente.close().catch(() => undefined);
    }
  }, []);

  /** Fecha as leituras WHEP; as fontes no gateway saem com o fim ou o cancelamento de cada transmissão (B3). */
  const fecharLeituras = useCallback(() => {
    for (const leitura of leituras.current.values()) {
      void leitura.fechar();
    }
    leituras.current.clear();
  }, []);

  const pararTudo = useCallback(() => {
    cancelarReconexoes();
    for (const ativa of ativas.current) {
      pararCaptura(ativa.camera.id);
      ativa.transmissao.fechar();
    }
    ativas.current = [];
    for (const fluxo of fluxosAbertos.current.values()) {
      fecharCamera(fluxo);
    }
    fluxosAbertos.current.clear();
    fecharLeituras();
    enderecos.current.clear();
    enderecosWhep.current.clear();
  }, [cancelarReconexoes, pararCaptura, fecharLeituras]);

  // Ao sair da tela: para as câmeras, fecha os WebSockets (sem avisar o servidor) e encerra os motores.
  useEffect(
    () => () => {
      pararTudo();
      fecharMotores();
    },
    [pararTudo, fecharMotores],
  );

  const emAndamento = etapa.fase === "iniciando" || etapa.fase === "ao-vivo" || etapa.fase === "encerrando";
  useAvisoAoSair(emAndamento);

  // Métricas de cada câmera no servidor, a cada 2 s (V8).
  const sessaoAoVivo = etapa.fase === "ao-vivo" ? etapa.sessaoId : null;
  useEffect(() => {
    if (sessaoAoVivo === null) {
      return;
    }
    const consultar = () => {
      for (const ativa of ativas.current) {
        exigir(
          cliente.GET("/api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}", {
            params: { path: { dojo_id: dojo.id, transmissao_id: ativa.transmissaoId } },
          }),
        )
          .then((saida) => {
            atualizar(ativa.camera.id, { metricas: saida.metricas });
          })
          .catch(() => undefined);
      }
    };
    const relogio = setInterval(consultar, 2000);
    return () => {
      clearInterval(relogio);
    };
  }, [sessaoAoVivo, cliente, dojo.id, atualizar]);

  // --- Câmeras -------------------------------------------------------------------------------------------------

  /**
   * Procura as câmeras do computador, quantas vezes a pessoa quiser. As marcadas continuam; a que foi desconectada sai
   * da lista e deixa de contar no limite. Uma falha que não diz quais câmeras existem mantém a lista anterior.
   */
  const procurarCameras = async () => {
    setErroCameras(null);
    setProcurando(true);
    let achadas: CameraDisponivel[] | null = null;
    try {
      achadas = await listarCameras();
    } catch (erro) {
      const motivo = erro instanceof ErroCamera ? erro.motivo : "camera-indisponivel";
      setErroCameras(motivo);
      if (motivo === "sem-camera" && cameras !== null) {
        achadas = [];
      }
    }
    setProcurando(false);
    if (achadas === null) {
      return;
    }
    const presentes = new Set(achadas.map((camera) => camera.id));
    const sumidas = escolhidas.filter((id) => !ehRtsp(id) && !presentes.has(id));
    setCameras(achadas);
    if (sumidas.length === 0) {
      return;
    }
    recomecarMotores();
    for (const id of sumidas) {
      const fluxo = fluxosAbertos.current.get(id);
      if (fluxo !== undefined) {
        fecharCamera(fluxo);
        fluxosAbertos.current.delete(id);
      }
    }
    setEscolhidas((atual) => atual.filter((id) => !sumidas.includes(id)));
    setFluxos((atual) => Object.fromEntries(Object.entries(atual).filter(([id]) => !sumidas.includes(id))));
  };

  const alternarCamera = async (camera: CameraDisponivel, ligar: boolean) => {
    if (motores.current.length > 0) {
      // O número de motores depende do número de câmeras: mudou, prepara de novo.
      fecharMotores();
      setMotor({ fase: "parado" });
      setAbertos(null);
    }
    if (!ligar) {
      setEscolhidas((atual) => atual.filter((id) => id !== camera.id));
      const fluxo = fluxosAbertos.current.get(camera.id);
      if (fluxo !== undefined) {
        fecharCamera(fluxo);
        fluxosAbertos.current.delete(camera.id);
        setFluxos((atual) => {
          return Object.fromEntries(Object.entries(atual).filter(([id]) => id !== camera.id));
        });
      }
      return;
    }
    setEscolhidas((atual) => (atual.includes(camera.id) ? atual : [...atual, camera.id]));
    try {
      const fluxo = await abrirCamera(camera.id);
      fluxosAbertos.current.set(camera.id, fluxo);
      setFluxos((atual) => ({ ...atual, [camera.id]: fluxo }));
    } catch (erro) {
      setEscolhidas((atual) => atual.filter((id) => id !== camera.id));
      setErroCameras(erro instanceof ErroCamera ? erro.motivo : "camera-indisponivel");
    }
  };

  /** O número de motores depende do número de câmeras: mudou, prepara de novo. */
  const recomecarMotores = () => {
    if (motores.current.length > 0) {
      fecharMotores();
      setMotor({ fase: "parado" });
      setAbertos(null);
    }
  };

  const adicionarFonte = (endereco: string, nome: string) => {
    recomecarMotores();
    numeroFonte.current += 1;
    const fonte = {
      id: `${PREFIXO_RTSP}${crypto.randomUUID()}`,
      rotulo: nome === "" ? t("ao_vivo.rtsp.rotulo", { n: numeroFonte.current }) : nome,
    };
    enderecos.current.set(fonte.id, endereco);
    setFontes((atual) => [...atual, fonte]);
    setEscolhidas((atual) => [...atual, fonte.id]);
  };

  const removerFonte = (id: string) => {
    recomecarMotores();
    enderecos.current.delete(id);
    setFontes((atual) => atual.filter((fonte) => fonte.id !== id));
    setEscolhidas((atual) => atual.filter((escolhida) => escolhida !== id));
  };

  const alternarCelular = ({ id, nome }: Celular, ligar: boolean) => {
    recomecarMotores();
    const cameraId = `${PREFIXO_CELULAR}${id}`;
    setCelularesMarcados((atual) => [...atual.filter((c) => c.id !== id), ...(ligar ? [{ id, nome }] : [])]);
    setEscolhidas((atual) => [...atual.filter((c) => c !== cameraId), ...(ligar ? [cameraId] : [])]);
  };

  /** Liga a captura da câmera ao vídeo do cartão; a transmissão e o relógio são os da `ativa`. */
  const ligarCaptura = async (ativa: Ativa, fluxo: MediaStream): Promise<() => void> => {
    const video = await videoDa(ativa.camera.id);
    if (video === undefined) {
      throw new ErroCamera("camera-indisponivel");
    }
    return capturar(
      video,
      fluxo,
      (quadro) => {
        ativa.captura.aoQuadro(quadro);
      },
      // Só vale sem o leitor direto (J2): a fonte RTSP usa a chegada ao navegador (W4, G8).
      ehRtsp(ativa.camera.id) ? "chegada" : "captura",
    );
  };

  /**
   * A fonte RTSP caiu depois de pronta (#253; RC4 a RC8): a captura dela para, a gravação termina ali, e a tela tenta
   * reconectar na mesma transmissão. As outras câmeras continuam.
   */
  const perderFonte = (id: string) => {
    if (!lutaNoAr.current) {
      caidasNoInicio.current.add(id);
      return;
    }
    const ativa = ativas.current.find((a) => a.camera.id === id);
    if (ativa === undefined) {
      return;
    }
    reconexoes.current.get(id)?.();
    pararCaptura(id);
    void leituras.current.get(id)?.fechar();
    leituras.current.delete(id);
    if (ativa.gravacao !== null) {
      // O vídeo novo é outra trilha: o arquivo fica com o trecho até a primeira queda (RC8).
      const arquivo = ativa.gravacao.parar();
      arquivo.catch(() => undefined);
      ativa.gravacao = { parar: () => arquivo };
      avisar(id, t("ao_vivo.avisos.video_ate_a_queda"));
    }
    atualizar(id, { sinal: "reconectando" });
    reconexoes.current.set(
      id,
      reconectar({
        tentar: (sinal) => reabrirFonte(ativa, sinal),
        // Um 4xx da API não muda com o tempo: a fonte saiu do gateway ou a transmissão terminou.
        definitiva: (erro) => erro instanceof ErroApi && erro.status >= 400 && erro.status < 500,
        aoVoltar: () => {
          reconexoes.current.delete(id);
          atualizar(id, { sinal: "ok" });
        },
        aoDesistir: () => {
          reconexoes.current.delete(id);
          atualizar(id, { sinal: "perdido" });
        },
      }),
    );
  };

  /** Uma tentativa: token novo, vídeo pelo WHEP e captura. O endereço da câmera não passa pela tela (RC6). */
  const reabrirFonte = async (ativa: Ativa, sinal: AbortSignal) => {
    const id = ativa.camera.id;
    const { token } = await exigir(
      cliente.POST("/api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}/fonte-rtsp/token", {
        params: { path: { dojo_id: dojo.id, transmissao_id: ativa.transmissaoId } },
        signal: sinal,
      }),
    );
    const leitura = await lerFonte(id, token, ESPERA_RECONEXAO_MS);
    let desligar: (() => void) | null = null;
    try {
      sinal.throwIfAborted();
      leituras.current.set(id, leitura);
      desligar = await ligarCaptura(ativa, leitura.fluxo);
      sinal.throwIfAborted();
    } catch (erro) {
      // Chegou tarde (a pessoa parou, ou o prazo acabou) ou a captura não ligou: nada fica aberto.
      desligar?.();
      if (leituras.current.get(id) === leitura) {
        leituras.current.delete(id);
      }
      void leitura.fechar();
      throw erro;
    }
    capturas.current.set(id, desligar);
    ativa.fluxo = leitura.fluxo;
    fluxosAbertos.current.set(id, leitura.fluxo);
    setFluxos((atual) => ({ ...atual, [id]: leitura.fluxo }));
  };

  /** O vídeo da fonte pelo WHEP, com os avisos de sinal e de perda no cartão. */
  const lerFonte = (id: string, token: string, esperaVideoMs?: number) =>
    lerWhep({
      url: enderecosWhep.current.get(id) ?? "",
      token,
      aoPerder: () => {
        perderFonte(id);
      },
      aoSinal: (comSinal) => {
        // Durante a reconexão, o aviso dela é que vale.
        if (!reconexoes.current.has(id)) {
          atualizar(id, { sinal: comSinal ? "ok" : "sem" });
        }
      },
      ...(esperaVideoMs === undefined ? {} : { esperaVideoMs }),
    });

  // --- Motores -------------------------------------------------------------------------------------------------

  const aoEvento = useCallback((evento: EngineEvent) => {
    setMotor((anterior) => {
      if (anterior.fase !== "pronto") {
        return anterior;
      }
      switch (evento.type) {
        case "fallback":
          return { ...anterior, modo: evento.to, gpu: null, motivo: evento.reason };
        case "failed":
          return { fase: "falha", falha: "execucao", detalhe: evento.reason };
        default:
          return { ...anterior, avisos: [...anterior.avisos, evento.reason] };
      }
    });
  }, []);

  const preparar = async () => {
    fecharMotores();
    const minha = geracao.current;
    const vale = () => geracao.current === minha;
    try {
      if (bytes.current === null) {
        setMotor({ fase: "baixando", progresso: { recebidos: 0, total: null } });
        const baixados = await baixarModelo(modelo, {
          progresso: (progresso) => {
            if (vale()) {
              setMotor({ fase: "baixando", progresso });
            }
          },
        });
        if (!vale()) {
          return;
        }
        bytes.current = baixados;
      }
    } catch (erro) {
      if (vale()) {
        setMotor({
          fase: "falha",
          falha: erro instanceof ErroModelo ? erro.motivo : "download",
          detalhe: detalheDe(erro),
        });
      }
      return;
    }
    setMotor({ fase: "abrindo" });
    try {
      const resultado = await abrirMotores(
        bytes.current,
        Math.max(1, escolhidas.length),
        (copia) => abrirMotor(modelo, copia, criarWorker, aoEvento),
        typeof navigator === "undefined" ? undefined : navigator.hardwareConcurrency,
      );
      if (!vale()) {
        for (const m of resultado.motores) {
          void m.cliente.close().catch(() => undefined);
        }
        return;
      }
      motores.current = resultado.motores;
      const [primeiro] = resultado.motores;
      const { mode, gpu, fallbackReason } = primeiro.pronto;
      setAbertos({ motores: resultado.motores.length, falhas: resultado.falhas });
      setMotor({ fase: "pronto", modo: mode, gpu, motivo: fallbackReason, avisos: [] });
    } catch (erro) {
      if (vale()) {
        setMotor({ fase: "falha", falha: falhaDaAbertura(erro), detalhe: detalheDe(erro) });
      }
    }
  };

  // --- Início --------------------------------------------------------------------------------------------------

  const camerasEscolhidas = [
    ...(cameras ?? []),
    ...celularesMarcados.map(({ id, nome }) => ({ id: `${PREFIXO_CELULAR}${id}`, rotulo: nome })),
    ...fontes,
  ].filter((c) => escolhidas.includes(c.id));

  /** O elemento de vídeo do cartão, que pode montar logo depois da troca de etapa. */
  const videoDa = async (id: string): Promise<HTMLVideoElement | undefined> => {
    for (let tentativa = 0; tentativa < 50; tentativa += 1) {
      const video = videos.current.get(id);
      if (video?.isConnected === true) {
        return video;
      }
      await new Promise((fim) => setTimeout(fim, 40));
    }
    return undefined;
  };

  /** Cadastra a fonte no gateway e espera o vídeo dela pelo WHEP (W2 e W3). */
  const abrirFonte = async (camera: CameraDisponivel, transmissaoId: string): Promise<MediaStream> => {
    const celular = celularDe(camera.id);
    const endereco = enderecos.current.get(camera.id) ?? "";
    enderecos.current.delete(camera.id);
    const fonte = await exigir(
      cliente.PUT("/api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}/fonte-rtsp", {
        params: { path: { dojo_id: dojo.id, transmissao_id: transmissaoId } },
        body: celular === null ? { endereco } : { camera_id: celular },
      }),
    );
    enderecosWhep.current.set(camera.id, fonte.whep_url);
    const leitura = await lerFonte(camera.id, fonte.token);
    leituras.current.set(camera.id, leitura);
    fluxosAbertos.current.set(camera.id, leitura.fluxo);
    setFluxos((atual) => ({ ...atual, [camera.id]: leitura.fluxo }));
    return leitura.fluxo;
  };

  const iniciar = async () => {
    const tipo = comGravacao ? tipoDeGravacao() : null;
    setEtapa({ fase: "iniciando" });
    setPaineis({});
    cancelarReconexoes();
    let sessaoId: string;
    const abertas: { camera: CameraDisponivel; fluxo: MediaStream; id: string }[] = [];
    const criadas: string[] = [];
    let fonteAtual: CameraDisponivel | null = null;
    try {
      sessaoId = await criarSessao(cliente, dojo.id, "luta", lado);
      for (const camera of camerasEscolhidas) {
        const rtsp = ehRtsp(camera.id);
        const local = fluxosAbertos.current.get(camera.id);
        if (!rtsp && local === undefined) {
          continue;
        }
        const saida = await exigir(
          cliente.POST("/api/v1/dojos/{dojo_id}/sessoes/{sessao_id}/transmissoes", {
            params: { path: { dojo_id: dojo.id, sessao_id: sessaoId } },
          }),
        );
        criadas.push(saida.id);
        fonteAtual = rtsp ? camera : null;
        const fluxo = local ?? (await abrirFonte(camera, saida.id));
        fonteAtual = null;
        abertas.push({ camera, fluxo, id: saida.id });
      }
    } catch (erro) {
      // O cancelamento de cada transmissão também tira a fonte RTSP do gateway (B3).
      for (const id of criadas) {
        void cancelarPorHttp(id);
      }
      for (const id of leituras.current.keys()) {
        fluxosAbertos.current.delete(id);
      }
      fecharLeituras();
      setFluxos((atual) => Object.fromEntries(Object.entries(atual).filter(([id]) => !ehRtsp(id))));
      const motivo = erro instanceof ErroWhep ? t(`ao_vivo.erros_rtsp.${erro.motivo}`) : mensagemErro(t, erro);
      setEtapa({
        fase: "falha",
        mensagem: fonteAtual === null ? motivo : t("ao_vivo.falha_fonte", { camera: fonteAtual.rotulo, motivo }),
        detalhe: null,
      });
      return;
    }

    // Início comum: as gravações começam, e o `timestamp_ms` zero de todas as câmeras é o instante seguinte (V4).
    const gravacoes = abertas.map(({ camera, fluxo }) => {
      if (tipo === null) {
        return null;
      }
      try {
        return gravar(fluxo, tipo);
      } catch {
        avisar(camera.id, t("ao_vivo.avisos.gravacao_falhou"));
        return null;
      }
    });
    const inicio = agora();
    const vagas: Vaga[] = motores.current.map((m) => ({ cliente: m.cliente, ocupado: false }));
    const lista: Ativa[] = abertas.map(({ camera, fluxo, id }, indice) => {
      const transmissao = criarTransmissao({
        abrir: () => new WebSocket(enderecoTransmissao(dojo.id, id)) as unknown as SocketVivo,
        aoMudar: (estado) => {
          atualizar(camera.id, { estado });
          if (estado.fase === "parada" && estado.erro !== null) {
            avisar(camera.id, t("ao_vivo.avisos.sem_conexao"));
          }
        },
      });
      const ativa: Ativa = {
        camera,
        fluxo,
        transmissaoId: id,
        transmissao,
        captura: criarCamera({
          vaga: motorDaCamera(vagas, indice),
          sourceId: `camera-${String(indice + 1)}-${crypto.randomUUID()}`,
          inicioMs: inicio,
          enviar: (quadro, capturadoMs) => {
            transmissao.enviar(quadro, capturadoMs);
          },
          pular: () => {
            transmissao.pular();
          },
          aoMedir: (medidas) => {
            atualizar(camera.id, { medidas });
          },
          aoFalhar: (erro) => {
            reconexoes.current.get(camera.id)?.();
            reconexoes.current.delete(camera.id);
            pararCaptura(camera.id);
            atualizar(camera.id, { erro: t("ao_vivo.avisos.motor_falhou", { detalhe: detalheDe(erro) }) });
          },
        }),
        gravacao: gravacoes[indice] ?? null,
      };
      return ativa;
    });
    ativas.current = lista;
    for (const ativa of lista) {
      atualizar(ativa.camera.id, { estado: ativa.transmissao.estado() });
    }
    try {
      for (const ativa of lista) {
        capturas.current.set(ativa.camera.id, await ligarCaptura(ativa, ativa.fluxo));
      }
    } catch (erro) {
      await cancelarTudo();
      setEtapa({
        fase: "falha",
        mensagem: t(`ao_vivo.erros_camera.${erro instanceof ErroCamera ? erro.motivo : "camera-indisponivel"}`),
        detalhe: erro instanceof ErroCamera ? null : detalheDe(erro),
      });
      return;
    }
    setEtapa({ fase: "ao-vivo", sessaoId });
    lutaNoAr.current = true;
    // A fonte que caiu enquanto as câmeras abriam começa a reconectar agora.
    const caidas = [...caidasNoInicio.current];
    caidasNoInicio.current.clear();
    for (const id of caidas) {
      perderFonte(id);
    }
  };

  const cancelarPorHttp = (transmissaoId: string) =>
    exigir(
      cliente.POST("/api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}/cancelar", {
        params: { path: { dojo_id: dojo.id, transmissao_id: transmissaoId } },
      }),
    ).catch(() => undefined);

  // --- Parar ---------------------------------------------------------------------------------------------------

  const verTransmissao = (transmissaoId: string) =>
    exigir(
      cliente.GET("/api/v1/dojos/{dojo_id}/transmissoes/{transmissao_id}", {
        params: { path: { dojo_id: dojo.id, transmissao_id: transmissaoId } },
      }),
    );

  /** Fecha uma câmera: vídeo declarado (se gravou), fim da transmissão, envio do vídeo e pedido da análise (V6, V7). */
  const finalizar = async (ativa: Ativa, sessaoId: string): Promise<Tarefa | null> => {
    const id = ativa.camera.id;
    const gravado = ativa.gravacao === null ? null : await ativa.gravacao.parar().catch(() => null);
    const estado = ativa.transmissao.estado();
    if (estado.fase === "parada" || estado.fase === "falhou") {
      if (estado.fase === "parada") {
        await cancelarPorHttp(ativa.transmissaoId);
      }
      atualizar(id, { erro: t("ao_vivo.avisos.camera_fora") });
      return null;
    }
    if (estado.aceitos + estado.pendentes === 0) {
      await ativa.transmissao.cancelar().catch(() => cancelarPorHttp(ativa.transmissaoId));
      atualizar(id, { erro: t("ao_vivo.avisos.sem_quadros") });
      return null;
    }
    try {
      const medidas = ativa.captura.medidas();
      const fps = medidasDa(ativa.fluxo).fps ?? medidas.fps;
      let criado: VideoDeclarado | null = null;
      if (
        gravado !== null &&
        gravado.size > 0 &&
        declaracao !== null &&
        medidas.largura !== null &&
        medidas.altura !== null &&
        fps !== null
      ) {
        atualizar(id, { passo: "video" });
        try {
          criado = await declararVideo(cliente, dojo.id, sessaoId, {
            arquivo: gravado,
            tipo: "video/webm",
            largura: medidas.largura,
            altura: medidas.altura,
            fps,
            declaracao,
          });
        } catch (erro) {
          avisar(id, t("ao_vivo.avisos.video_falhou", { motivo: mensagemErro(t, erro) }));
        }
      } else if (ativa.gravacao !== null) {
        avisar(id, t("ao_vivo.avisos.video_vazio"));
      }
      atualizar(id, { passo: "poses" });
      let poseId: string;
      try {
        poseId = await ativa.transmissao.concluir(criado?.video.id ?? null);
      } catch (erro) {
        if (criado !== null && erro instanceof ErroTransmissao && ativa.transmissao.estado().fase === "ao-vivo") {
          // O vídeo não serviu, e a transmissão continua aberta: conclui sem ele.
          avisar(
            id,
            t("ao_vivo.avisos.video_falhou", { motivo: t(`erros.${erro.codigo}`, { defaultValue: erro.codigo }) }),
          );
          criado = null;
          poseId = await ativa.transmissao.concluir(null);
        } else if (erro instanceof ErroTransmissao && erro.codigo === "transmissao-encerrada") {
          // A conexão caiu depois do fim: a transmissão pode ter sido concluída.
          const saida = await verTransmissao(ativa.transmissaoId);
          if (saida.pose_id === null) {
            throw erro;
          }
          poseId = saida.pose_id;
        } else {
          throw erro;
        }
      }
      if (criado !== null && gravado !== null) {
        atualizar(id, { passo: "envio_video" });
        try {
          await subirVideo(cliente, dojo.id, criado, { arquivo: gravado, tipo: "video/webm" });
        } catch (erro) {
          avisar(id, t("ao_vivo.avisos.video_falhou", { motivo: mensagemErro(t, erro) }));
        }
      }
      verTransmissao(ativa.transmissaoId)
        .then((saida) => {
          atualizar(id, { metricas: saida.metricas });
        })
        .catch(() => undefined);
      atualizar(id, { passo: "analise" });
      const tarefa = await pedirAnalise(cliente, dojo.id, sessaoId, poseId, crypto.randomUUID());
      atualizar(id, { tarefa });
      return tarefa;
    } catch (erro) {
      const mensagem =
        erro instanceof ErroTransmissao
          ? t(`erros.${erro.codigo}`, { defaultValue: t("ao_vivo.avisos.falhou", { codigo: erro.codigo }) })
          : mensagemErro(t, erro);
      atualizar(id, { erro: mensagem });
      return null;
    }
  };

  const parar = async () => {
    if (etapa.fase !== "ao-vivo") {
      return;
    }
    const sessaoId = etapa.sessaoId;
    setConfirmarCancelamento(false);
    setEtapa({ fase: "encerrando", sessaoId });
    cancelarReconexoes();
    const lista = ativas.current;
    for (const ativa of lista) {
      pararCaptura(ativa.camera.id);
    }
    await Promise.all(lista.map((ativa) => ativa.captura.parar()));
    const resultados = await Promise.all(lista.map((ativa) => finalizar(ativa, sessaoId)));
    for (const fluxo of fluxosAbertos.current.values()) {
      fecharCamera(fluxo);
    }
    fluxosAbertos.current.clear();
    fecharLeituras();
    setFluxos({});
    fecharMotores();
    tarefas.current = lista.flatMap((ativa, i) => {
      const tarefa = resultados[i];
      return tarefa === null ? [] : [{ cameraId: ativa.camera.id, tarefa }];
    });
    if (tarefas.current.length === 0) {
      setEtapa({ fase: "falha", mensagem: t("ao_vivo.nenhuma_pose"), detalhe: null });
      return;
    }
    setEtapa({ fase: "analisando", sessaoId });
  };

  // Acompanha as análises pedidas; no fim, abre o resultado da primeira concluída, com a grade da luta (V7).
  const analisando = etapa.fase === "analisando";
  useEffect(() => {
    if (!analisando) {
      return;
    }
    let vivo = true;
    const finais = new Map<string, Tarefa>();
    const conferir = () => {
      if (!vivo || finais.size < tarefas.current.length) {
        return;
      }
      const concluida = tarefas.current
        .map(({ cameraId }) => finais.get(cameraId))
        .find((tarefa) => tarefa?.situacao === "concluida" && tarefa.analise_id !== null);
      if (concluida?.analise_id !== undefined && concluida.analise_id !== null) {
        setEtapa({ fase: "concluida" });
        void navegar(caminhoResultado(dojo.id, concluida.analise_id));
      } else {
        setEtapa({ fase: "falha", mensagem: t("ao_vivo.nenhuma_analise"), detalhe: null });
      }
    };
    const paradas = tarefas.current.map(({ cameraId, tarefa }) =>
      acompanharTarefa({
        dojoId: dojo.id,
        tarefaId: tarefa.id,
        abrir: (): SocketLike => abrirSocket(),
        consultar: () =>
          exigir(
            cliente.GET("/api/v1/dojos/{dojo_id}/tarefas/{tarefa_id}", {
              params: { path: { dojo_id: dojo.id, tarefa_id: tarefa.id } },
            }),
          ),
        aoMudar: (atual) => {
          if (!vivo) {
            return;
          }
          atualizar(cameraId, { tarefa: atual });
          if (encerrada(atual)) {
            if (atual.situacao === "falhou") {
              const codigo = atual.erro ?? "erro-interno";
              atualizar(cameraId, {
                erro: t(`analise.erros_tarefa.${codigo}`, { defaultValue: t("analise.erros_tarefa.generico") }),
              });
            }
            finais.set(cameraId, atual);
            conferir();
          }
        },
        aoFalhar: (erro) => {
          if (!vivo) {
            return;
          }
          atualizar(cameraId, { erro: mensagemErro(t, erro) });
          finais.set(cameraId, { ...tarefa, situacao: "falhou" });
          conferir();
        },
      }),
    );
    return () => {
      vivo = false;
      for (const pararTarefa of paradas) {
        pararTarefa();
      }
    };
    // As tarefas são acompanhadas uma vez, ao entrar nesta fase.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [analisando]);

  // --- Cancelar ------------------------------------------------------------------------------------------------

  async function cancelarTudo() {
    cancelarReconexoes();
    const lista = ativas.current;
    for (const ativa of lista) {
      pararCaptura(ativa.camera.id);
    }
    await Promise.all(lista.map((ativa) => ativa.captura.parar()));
    await Promise.all(
      lista.map(async (ativa) => {
        await ativa.gravacao?.parar().catch(() => null);
        await ativa.transmissao.cancelar().catch(() => cancelarPorHttp(ativa.transmissaoId));
      }),
    );
    pararTudo();
    setFluxos({});
    fecharMotores();
  }

  const cancelar = async () => {
    setConfirmarCancelamento(false);
    setEtapa({ fase: "cancelando" });
    await cancelarTudo();
    setEtapa({ fase: "cancelada" });
  };

  // --- Tela ----------------------------------------------------------------------------------------------------

  const registrar = (id: string) => (elemento: HTMLVideoElement | null) => {
    if (elemento === null) {
      videos.current.delete(id);
    } else {
      videos.current.set(id, elemento);
    }
  };
  const escondidaS = useJanelaEscondida(etapa.fase === "ao-vivo");
  const ocupadoMotor = motor.fase === "baixando" || motor.fase === "abrindo";
  // GG1: um celular marcado que pausou, sumiu ou entrou em outra luta faria a luta inteira falhar ao começar.
  const idsMarcados = new Set(celularesMarcados.map((c) => c.id));
  const celularesFora = (celulares ?? []).filter((c) => idsMarcados.has(c.id) && c.situacao !== "pronta");
  const prontoParaIniciar =
    celularesFora.length === 0 &&
    motor.fase === "pronto" &&
    escolhidas.length > 0 &&
    escolhidas.every((id) => id in fluxos || ehRtsp(id)) &&
    (!comGravacao || declaracao !== null);
  const compartilhado = abertos !== null && abertos.motores < escolhidas.length;

  if (etapa.fase === "preparar") {
    return (
      <div className="flex flex-col gap-6">
        <section className="flex flex-col gap-2">
          <h2 className="text-lg font-bold">{t("ao_vivo.passo_cameras")}</h2>
          <p className="text-sm text-texto-suave">{t("ao_vivo.cameras_texto", { maximo: CAMERAS_MAXIMAS })}</p>
          <div className="flex flex-wrap items-center gap-3">
            <Botao
              type="button"
              variante={cameras === null ? "primaria" : "contorno"}
              disabled={procurando}
              onClick={() => void procurarCameras()}
            >
              {cameras === null ? t("ao_vivo.procurar") : t("ao_vivo.procurar_de_novo")}
            </Botao>
            <p role="status" className="text-sm text-texto-suave">
              {procurando
                ? t("ao_vivo.procurando")
                : cameras !== null && t("ao_vivo.encontradas", { total: cameras.length })}
            </p>
          </div>
          {cameras !== null && (
            <ul className="flex flex-col gap-1">
              {cameras.map((camera) => {
                const marcada = escolhidas.includes(camera.id);
                return (
                  <li key={camera.id} className="flex items-center gap-2">
                    <input
                      id={`camera-${camera.id}`}
                      type="checkbox"
                      checked={marcada}
                      disabled={!marcada && escolhidas.length >= CAMERAS_MAXIMAS}
                      onChange={(evento) => void alternarCamera(camera, evento.target.checked)}
                    />
                    <label htmlFor={`camera-${camera.id}`} className="text-sm">
                      {camera.rotulo}
                    </label>
                  </li>
                );
              })}
            </ul>
          )}
          {erroCameras !== null && (
            <p role="alert" className="text-sm font-medium">
              {t(`ao_vivo.erros_camera.${erroCameras}`)}
            </p>
          )}
          {celulares !== null && (
            <SeusCelulares
              celulares={celulares}
              marcados={idsMarcados}
              cheio={escolhidas.length >= CAMERAS_MAXIMAS}
              aoAlternar={alternarCelular}
            />
          )}
          <AdicionarFonteRtsp desabilitado={escolhidas.length >= CAMERAS_MAXIMAS} aoAdicionar={adicionarFonte} />
          {fontes.length > 0 && (
            <ul className="flex flex-col gap-1">
              {fontes.map((fonte) => (
                <li key={fonte.id} className="flex items-center gap-2 text-sm">
                  <span>{fonte.rotulo}</span>
                  <Botao
                    type="button"
                    variante="contorno"
                    onClick={() => {
                      removerFonte(fonte.id);
                    }}
                  >
                    {t("ao_vivo.rtsp.remover", { camera: fonte.rotulo })}
                  </Botao>
                </li>
              ))}
            </ul>
          )}
          {camerasEscolhidas.length > 0 && (
            <div className="grid gap-3 sm:grid-cols-2">
              {camerasEscolhidas.map((camera, i) => (
                <CartaoCamera
                  key={camera.id}
                  numero={i + 1}
                  camera={camera}
                  painel={PAINEL_VAZIO}
                  fluxo={fluxos[camera.id]}
                  registrar={registrar(camera.id)}
                  rtsp={ehRtsp(camera.id)}
                />
              ))}
            </div>
          )}
        </section>

        <section className="flex flex-col gap-2">
          <h2 className="text-lg font-bold">{t("ao_vivo.passo_motor")}</h2>
          <p className="text-sm text-texto-suave">{t("ao_vivo.motor_texto")}</p>
          {motor.fase !== "pronto" && (
            <div>
              <Botao type="button" disabled={ocupadoMotor || escolhidas.length === 0} onClick={() => void preparar()}>
                {motor.fase === "falha" ? t("motor.tentar") : t("motor.preparar")}
              </Botao>
            </div>
          )}
          <SituacaoMotor estado={motor} />
          {motor.fase === "pronto" && abertos !== null && (
            <p className="text-sm">{t("ao_vivo.motores", { motores: abertos.motores, cameras: escolhidas.length })}</p>
          )}
          {compartilhado && (
            <p role="note" className="text-sm text-texto-suave">
              {t("ao_vivo.compartilhado")}
            </p>
          )}
          {abertos?.falhas.map((falha) => (
            <p key={falha} className="text-sm text-texto-suave">
              {t("motor.detalhe", { detalhe: falha })}
            </p>
          ))}
        </section>

        <section className="flex flex-col gap-3">
          <h2 className="text-lg font-bold">{t("ao_vivo.passo_inicio")}</h2>
          <EscolherLado nome="lado-luta-ao-vivo" valor={lado} aoMudar={setLado} />
          <OpcaoGravacao comGravacao={comGravacao} setComGravacao={setComGravacao} setDeclaracao={setDeclaracao} />
          <p role="note" className="text-sm">
            {t("ao_vivo.janela.deixe_visivel")}
          </p>
          {celularesFora.map((celular) => (
            <p key={celular.id} role="alert" className="text-sm font-medium">
              {t(`ao_vivo.celulares.bloqueio.${celular.situacao}`, { nome: celular.nome })}
            </p>
          ))}
          <div>
            <Botao type="button" disabled={!prontoParaIniciar} onClick={() => void iniciar()}>
              {t("ao_vivo.iniciar")}
            </Botao>
          </div>
        </section>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      {etapa.fase === "iniciando" && <p role="status">{t("ao_vivo.iniciando")}</p>}
      {etapa.fase === "encerrando" && <p role="status">{t("ao_vivo.encerrando")}</p>}
      {etapa.fase === "analisando" && <p role="status">{t("ao_vivo.analisando")}</p>}
      {etapa.fase === "cancelando" && <p role="status">{t("ao_vivo.cancelando")}</p>}
      {etapa.fase === "cancelada" && <p role="status">{t("ao_vivo.cancelada")}</p>}
      {etapa.fase === "falha" && (
        <div role="alert" className="flex flex-col gap-1">
          <p className="font-medium">{etapa.mensagem}</p>
          {etapa.detalhe !== null && (
            <p className="text-sm text-texto-suave">{t("motor.detalhe", { detalhe: etapa.detalhe })}</p>
          )}
        </div>
      )}

      {camerasEscolhidas.length > 0 && etapa.fase !== "cancelada" && (
        <div className="grid gap-3 sm:grid-cols-2">
          {camerasEscolhidas.map((camera, i) => (
            <CartaoCamera
              key={camera.id}
              numero={i + 1}
              camera={camera}
              painel={paineis[camera.id] ?? PAINEL_VAZIO}
              fluxo={fluxos[camera.id]}
              registrar={registrar(camera.id)}
              rtsp={ehRtsp(camera.id)}
            />
          ))}
        </div>
      )}

      {etapa.fase === "ao-vivo" && (
        <div className="flex flex-col gap-2">
          {confirmarCancelamento ? (
            <div role="alertdialog" aria-label={t("ao_vivo.cancelar")} className="flex flex-col gap-2">
              <p className="text-sm">{t("ao_vivo.confirmar_cancelamento")}</p>
              <div className="flex gap-2">
                <Botao type="button" onClick={() => void cancelar()}>
                  {t("ao_vivo.sim_cancelar")}
                </Botao>
                <Botao
                  type="button"
                  variante="contorno"
                  onClick={() => {
                    setConfirmarCancelamento(false);
                  }}
                >
                  {t("ao_vivo.voltar")}
                </Botao>
              </div>
            </div>
          ) : (
            <div className="flex gap-2">
              <Botao type="button" onClick={() => void parar()}>
                {t("ao_vivo.parar")}
              </Botao>
              <Botao
                type="button"
                variante="contorno"
                onClick={() => {
                  setConfirmarCancelamento(true);
                }}
              >
                {t("ao_vivo.cancelar")}
              </Botao>
            </div>
          )}
        </div>
      )}

      {escondidaS > 0 && etapa.fase !== "cancelada" && etapa.fase !== "falha" && (
        // Preso embaixo da tela, para ser visto com a página rolada e não cobrir os avisos sobre a imagem (#247).
        <p role="alert" className="sticky bottom-4 z-20 rounded-md bg-black/90 p-3 text-center font-medium text-white">
          {t(capturaComJanelaEscondida() ? "ao_vivo.janela.menos_quadros" : "ao_vivo.janela.parou", {
            segundos: escondidaS,
          })}
        </p>
      )}

      {(etapa.fase === "falha" || etapa.fase === "cancelada") && (
        <div className="flex gap-2">
          <Link to={`/dojo/${dojo.id}/analises`} className="text-sm underline">
            {t("ao_vivo.ir_analises")}
          </Link>
        </div>
      )}
    </div>
  );
}

/**
 * Luta ao vivo (F08-06b, #225; decisões V1 a V10). Até 4 câmeras do navegador; a pose de cada uma é calculada aqui,
 * e os pontos vão ao servidor pela transmissão ao vivo da F08-06a. Ao parar, cada câmera vira uma pose guardada, com o
 * vídeo gravado junto, se a pessoa escolheu, e a análise de cada uma é pedida. Só o kendoca, com o consentimento de
 * serviço vigente no dojo, como na nova luta.
 */
export function LutaAoVivo() {
  const { t } = useTranslation();
  const { cliente, config } = useSistema();
  const { dojo, papeis } = useDojo();
  const kendoca = papeis.includes("kendoca");
  const consentimentos = useQuery({
    queryKey: ["consentimentos", dojo.id],
    queryFn: ({ signal }) =>
      exigir(cliente.GET("/api/v1/dojos/{dojo_id}/consentimentos", { params: { path: { dojo_id: dojo.id } }, signal })),
    enabled: kendoca && config.modelo !== undefined,
  });

  const titulo = <h2 className="text-xl font-bold">{t("ao_vivo.titulo")}</h2>;
  if (!kendoca) {
    return (
      <div className="flex flex-col gap-2">
        {titulo}
        <p role="alert">{t("analise.so_kendoca")}</p>
      </div>
    );
  }
  if (config.modelo === undefined) {
    return (
      <div className="flex flex-col gap-2">
        {titulo}
        <div role="alert" className="flex flex-col gap-1">
          <p className="font-medium">{t("motor.indisponivel.titulo")}</p>
          <p className="text-sm text-texto-suave">{t("motor.indisponivel.texto")}</p>
        </div>
      </div>
    );
  }
  if (consentimentos.isPending) {
    return <Carregando />;
  }
  if (consentimentos.isError) {
    return <FalhaAoCarregar erro={consentimentos.error} tentar={() => void consentimentos.refetch()} />;
  }
  const servico = consentimentos.data.some((c) => c.finalidade === "servico" && c.revogado_em === null);
  return (
    <div className="flex flex-col gap-4">
      {titulo}
      <p className="text-texto-suave">{t("ao_vivo.texto")}</p>
      {servico ? (
        <Fluxo modelo={config.modelo} />
      ) : (
        <div role="alert" className="flex flex-col gap-1">
          <p className="font-medium">{t("analise.sem_consentimento")}</p>
          <Link to="/conta/consentimentos" className="text-sm underline">
            {t("analise.ir_consentimentos")}
          </Link>
        </div>
      )}
    </div>
  );
}
