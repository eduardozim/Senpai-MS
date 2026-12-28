import { Botao, cn, Estado } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { memo, useCallback, useEffect, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { ErroApi, exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta, Campo } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { mensagemErro } from "../../erros";
import { campo } from "../../formulario";
import { esquecer, haLembrados } from "../../importacao/lembrados";
import {
  caminhoDo,
  ehVideo,
  idNoNome,
  lerPasta,
  procurarRegistrados,
  separar,
  type AndamentoLeitura,
  type Lido,
  type Separados,
} from "../../importacao/pasta";
import { CHAVE_LAB, idDoYoutube, type Fonte, type LabVideo } from "../../laboratorio";
import { useNumeros } from "../../numeros";
import { useLicencas } from "./consultas";
import { ComFonte } from "./fonte";
import { LicencaEFinalidade } from "./opcoes";

/** Linhas mostradas por vez: uma pasta pode ter centenas de vídeos. */
const LINHAS = 100;

type Resultado = { registrado: true } | { registrado: false; mensagem: string };

interface Lista extends Separados {
  ilegiveis: File[];
  parada: boolean;
}

type Etapa =
  | { fase: "escolher" }
  | { fase: "lendo"; andamento: AndamentoLeitura }
  | { fase: "falha"; mensagem: string }
  | { fase: "lista"; lista: Lista };

interface PropsNovo {
  lido: Lido;
  /** O texto do campo do YouTube; `null` nas gravações próprias, que não têm ID. */
  youtube: string | null;
  resultado: Resultado | undefined;
  travado: boolean;
  aoMudar: (sha256: string, texto: string) => void;
}

const Novo = memo(function Novo({ lido, youtube, resultado, travado, aoMudar }: PropsNovo) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  const pronto = resultado?.registrado === true;
  return (
    <li className="flex flex-col gap-2 rounded-md border border-borda p-3 text-sm">
      <p className="font-medium wrap-anywhere">{caminhoDo(lido.arquivo)}</p>
      <p className="text-texto-suave">
        {t("laboratorio.importar.tamanho", { tamanho: decimal(lido.arquivo.size / 1024 ** 2, 1) })}
      </p>
      {youtube !== null && !pronto && (
        <>
          <Campo
            rotulo={t("laboratorio.video.youtube")}
            value={youtube}
            maxLength={300}
            disabled={travado}
            onChange={(evento) => {
              aoMudar(lido.sha256, evento.currentTarget.value);
            }}
          />
          {idDoYoutube(youtube) === null && (
            <Estado tipo="atencao">
              {t(youtube.trim() === "" ? "laboratorio.importar.falta_id" : "laboratorio.video.link_invalido")}
            </Estado>
          )}
        </>
      )}
      {pronto && <Estado tipo="sucesso">{t("laboratorio.importar.registrado")}</Estado>}
      <Alerta>{resultado?.registrado === false ? resultado.mensagem : null}</Alerta>
    </li>
  );
});

function Arquivos({ titulo, itens }: { titulo: string; itens: { arquivo: File; nota?: string | undefined }[] }) {
  if (itens.length === 0) {
    return null;
  }
  return (
    <details className="text-sm">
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

/** Confere e registra os vídeos novos, um por vez, com a mesma licença e a mesma finalidade (LE2 e LF5). */
function Lote({ fonte, lista }: { fonte: Fonte; lista: Lista }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const id = useId();
  const licencas = useLicencas(fonte.id);
  const formulario = useRef<HTMLFormElement>(null);
  const controle = useRef<AbortController | null>(null);
  const doCanal = fonte.tipo === "youtube";
  const [textos, setTextos] = useState<ReadonlyMap<string, string>>(
    () => new Map(lista.novos.map(({ arquivo, sha256 }) => [sha256, idNoNome(arquivo.name) ?? ""])),
  );
  // Quem está sem ID vem primeiro. A ordem não muda enquanto a pessoa digita.
  const [novos] = useState(() =>
    doCanal
      ? [...lista.novos].sort(
          (a, b) => Number(idNoNome(a.arquivo.name) !== null) - Number(idNoNome(b.arquivo.name) !== null),
        )
      : lista.novos,
  );
  const [resultados, setResultados] = useState<ReadonlyMap<string, Resultado>>(new Map());
  const [andamento, setAndamento] = useState<{ feitos: number; total: number } | null>(null);
  const [falha, setFalha] = useState<string | null>(null);
  const [visiveis, setVisiveis] = useState(LINHAS);

  useEffect(() => () => controle.current?.abort(), []);

  const aoMudar = useCallback((sha256: string, texto: string) => {
    setTextos((antes) => new Map(antes).set(sha256, texto));
  }, []);

  const idDe = (sha256: string) => idDoYoutube(textos.get(sha256) ?? "");
  const faltam = novos.filter(({ sha256 }) => resultados.get(sha256)?.registrado !== true);
  const prontos = faltam.filter(({ sha256 }) => !doCanal || idDe(sha256) !== null);
  const semId = faltam.length - prontos.length;

  const registrar = async (dados: FormData) => {
    const atual = new AbortController();
    controle.current = atual;
    setFalha(null);
    for (const [feitos, { arquivo, sha256 }] of prontos.entries()) {
      if (atual.signal.aborted) {
        break;
      }
      setAndamento({ feitos, total: prontos.length });
      let resultado: Resultado;
      try {
        await exigir(
          cliente.POST("/api/v1/admin/laboratorio/videos", {
            body: {
              fonte_id: fonte.id,
              licenca_id: campo(dados, "licenca") || null,
              sha256,
              tamanho_bytes: arquivo.size,
              youtube_id: doCanal ? idDe(sha256) : null,
              finalidade: campo(dados, "finalidade") as LabVideo["finalidade"],
            },
          }),
        );
        resultado = { registrado: true };
      } catch (erro) {
        // Só o vídeo repetido é um problema daquele vídeo; o resto aconteceria com todos os seguintes.
        if (!(erro instanceof ErroApi) || erro.codigo !== "video-repetido") {
          setFalha(mensagemErro(t, erro));
          break;
        }
        resultado = { registrado: false, mensagem: mensagemErro(t, erro) };
      }
      setResultados((antes) => new Map(antes).set(sha256, resultado));
    }
    setAndamento(null);
    await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
  };

  return (
    <section aria-labelledby={id} className="flex flex-col gap-4">
      <h2 id={id} className="text-lg font-bold">
        {t("laboratorio.importar.novos", { n: novos.length })}
      </h2>
      {novos.length === 0 ? (
        <p className="text-sm text-texto-suave">{t("laboratorio.importar.nenhum_novo")}</p>
      ) : (
        <>
          <form
            ref={formulario}
            aria-label={t("laboratorio.importar.lote")}
            className="flex max-w-md flex-col gap-3"
            onSubmit={(evento) => {
              evento.preventDefault();
            }}
          >
            <p className="text-sm text-texto-suave">{t("laboratorio.importar.lote_texto")}</p>
            <LicencaEFinalidade licencas={licencas.data ?? []} />
            {semId > 0 && (
              <p className="text-sm">
                <Estado tipo="atencao">{t("laboratorio.importar.sem_id", { n: semId })}</Estado>
              </p>
            )}
            <Alerta>{falha}</Alerta>
            {andamento === null ? (
              <div>
                <Confirmar
                  variante="primaria"
                  desabilitado={prontos.length === 0 || licencas.isPending}
                  rotulo={t("laboratorio.importar.registrar", { n: prontos.length })}
                  titulo={t("laboratorio.importar.registrar_titulo", { n: prontos.length })}
                  texto={t("laboratorio.importar.registrar_texto")}
                  acao={() => {
                    // Fecha a confirmação na hora: o andamento aparece na página.
                    void registrar(new FormData(formulario.current ?? undefined));
                    return Promise.resolve();
                  }}
                />
              </div>
            ) : (
              <div className="flex flex-wrap items-center gap-3">
                <p role="status" className="text-sm">
                  <Estado tipo="processamento">
                    {t("laboratorio.importar.registrando", {
                      n: andamento.feitos + 1,
                      total: andamento.total,
                    })}
                  </Estado>
                </p>
                <Botao type="button" variante="contorno" onClick={() => controle.current?.abort()}>
                  {t("laboratorio.importar.parar")}
                </Botao>
              </div>
            )}
          </form>
          <ul className="flex flex-col gap-2">
            {novos.slice(0, visiveis).map((lido) => (
              <Novo
                key={lido.sha256}
                lido={lido}
                youtube={doCanal ? (textos.get(lido.sha256) ?? "") : null}
                resultado={resultados.get(lido.sha256)}
                travado={andamento !== null}
                aoMudar={aoMudar}
              />
            ))}
          </ul>
          {novos.length > visiveis && (
            <div>
              <Botao
                type="button"
                variante="contorno"
                onClick={() => {
                  setVisiveis(visiveis + LINHAS);
                }}
              >
                {t("laboratorio.importar.mais", { n: novos.length - visiveis })}
              </Botao>
            </div>
          )}
        </>
      )}
      <Arquivos
        titulo={t("laboratorio.importar.registrados", { n: lista.registrados.length })}
        itens={lista.registrados.map(({ arquivo, video }) => ({
          arquivo,
          nota:
            video.retirado_em !== null
              ? t("laboratorio.importar.ja_retirado")
              : video.fonte_id !== fonte.id
                ? t("laboratorio.importar.outro_canal")
                : undefined,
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
    </section>
  );
}

function Importar({ fonte }: { fonte: Fonte }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const entrada = useRef<HTMLInputElement>(null);
  const controle = useRef<AbortController | null>(null);
  const [arquivos, setArquivos] = useState<File[]>([]);
  const [ignorados, setIgnorados] = useState(0);
  const [etapa, setEtapa] = useState<Etapa>({ fase: "escolher" });
  const [lembrados, setLembrados] = useState(haLembrados);

  useEffect(() => () => controle.current?.abort(), []);

  const ler = async (videos: File[]) => {
    const atual = new AbortController();
    controle.current = atual;
    setEtapa({ fase: "lendo", andamento: { prontos: 0, total: videos.length, fracao: 0 } });
    const leitura = await lerPasta(
      videos,
      (andamento) => {
        setEtapa({ fase: "lendo", andamento });
      },
      atual.signal,
    );
    setLembrados(haLembrados());
    try {
      const registrados = await procurarRegistrados(cliente, [...new Set(leitura.lidos.map((l) => l.sha256))]);
      const { ilegiveis, parada } = leitura;
      setEtapa({ fase: "lista", lista: { ...separar(leitura.lidos, registrados), ilegiveis, parada } });
    } catch (erro) {
      setEtapa({ fase: "falha", mensagem: mensagemErro(t, erro) });
    }
  };

  const reler = (
    <div>
      <Botao type="button" variante="contorno" onClick={() => void ler(arquivos)}>
        {t("laboratorio.importar.continuar")}
      </Botao>
    </div>
  );

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col items-start gap-1">
        <Link to=".." relative="path" className="text-sm underline">
          {t("laboratorio.importar.voltar", { nome: fonte.nome })}
        </Link>
        <h1 className="text-2xl font-bold">{t("laboratorio.importar.titulo")}</h1>
        <p className="max-w-prose text-sm text-texto-suave">{t("laboratorio.importar.texto")}</p>
      </div>
      {etapa.fase !== "lendo" && (
        <div className="flex flex-col gap-2">
          <div>
            <Botao type="button" onClick={() => entrada.current?.click()}>
              {t("laboratorio.importar.escolher")}
            </Botao>
          </div>
          {/* Escondido: limpo a cada escolha, ele diria "nenhum arquivo" com a pasta já lida. */}
          <input
            ref={entrada}
            aria-label={t("laboratorio.importar.pasta")}
            hidden
            type="file"
            multiple
            webkitdirectory=""
            onChange={(evento) => {
              const todos = [...(evento.currentTarget.files ?? [])];
              // Limpo, o campo aceita a mesma pasta de novo.
              evento.currentTarget.value = "";
              if (todos.length === 0) {
                return;
              }
              const videos = todos.filter(ehVideo);
              setArquivos(videos);
              setIgnorados(todos.length - videos.length);
              void ler(videos);
            }}
          />
          <p className="max-w-prose text-sm text-texto-suave">{t("laboratorio.importar.aviso_navegador")}</p>
          {lembrados && (
            <div className="flex max-w-prose flex-col items-start gap-2">
              <p className="text-sm text-texto-suave">{t("laboratorio.importar.lembrados")}</p>
              <Botao
                type="button"
                variante="contorno"
                tamanho="pequeno"
                onClick={() => {
                  esquecer();
                  setLembrados(false);
                }}
              >
                {t("laboratorio.importar.esquecer")}
              </Botao>
            </div>
          )}
        </div>
      )}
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
            aria-label={t("laboratorio.importar.titulo")}
            className={cn(
              "h-2 w-full appearance-none overflow-hidden rounded-full bg-borda",
              "[&::-moz-progress-bar]:bg-primaria [&::-webkit-progress-bar]:bg-borda",
              "[&::-webkit-progress-value]:bg-primaria",
            )}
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
      {etapa.fase === "falha" && (
        <>
          <Alerta>{etapa.mensagem}</Alerta>
          {reler}
        </>
      )}
      {etapa.fase === "lista" && (
        <>
          {ignorados > 0 && (
            <p className="text-sm text-texto-suave">{t("laboratorio.importar.ignorados", { n: ignorados })}</p>
          )}
          {etapa.lista.parada && (
            <>
              <p className="text-sm">
                <Estado tipo="atencao">{t("laboratorio.importar.parada")}</Estado>
              </p>
              {reler}
            </>
          )}
          <Lote fonte={fonte} lista={etapa.lista} />
        </>
      )}
    </div>
  );
}

/** Importar uma pasta de vídeos para a fonte (F09-03b, #299; decisões LE1 a LE3 e LF2 a LF5). */
export function ImportarLaboratorio() {
  return <ComFonte>{(fonte) => <Importar fonte={fonte} />}</ComFonte>;
}
