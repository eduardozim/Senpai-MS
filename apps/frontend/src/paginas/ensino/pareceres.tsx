import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { Botao } from "@senpai/ui";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar, SemFuncao } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { useDojo } from "../dojo/layout";
import { EscolherAluno } from "./aluno";
import { AreaDeTexto } from "./area-de-texto";

const TAMANHO = 50;
const TIPOS = ["avaliacao", "feedback"] as const;

function ListaDePareceres({ kendocaId }: { kendocaId: string | null }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const datas = useDatas();
  const { dojo } = useDojo();
  const lista = useInfiniteQuery({
    queryKey: ["pareceres", dojo.id, kendocaId],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/pareceres", {
          params: { path: { dojo_id: dojo.id }, query: { limite: TAMANHO, antes: pageParam, kendoca_id: kendocaId } },
          signal,
        }),
      ),
    getNextPageParam: (pagina) => (pagina.length < TAMANHO ? null : (pagina.at(-1)?.criada_em ?? null)),
  });
  if (lista.isPending) {
    return <Carregando />;
  }
  if (lista.isError) {
    return <FalhaAoCarregar erro={lista.error} tentar={() => void lista.refetch()} />;
  }
  const pareceres = lista.data.pages.flat();
  return (
    <>
      {pareceres.length === 0 ? (
        <p className="text-sm text-texto-suave">{t("ensino.pareceres.vazio")}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {pareceres.map((parecer) => (
            <li key={parecer.id} className="flex flex-col gap-1 rounded-md border border-borda p-3 text-sm">
              <p className="font-medium">
                {t("ensino.pareceres.item", {
                  tipo: t(`ensino.pareceres.tipos.${parecer.tipo}`),
                  autor: parecer.autor_nome,
                  data: datas.instante(parecer.criada_em),
                })}
              </p>
              <p className="whitespace-pre-line">{parecer.texto}</p>
            </li>
          ))}
        </ul>
      )}
      {lista.hasNextPage && (
        <div>
          <Botao
            type="button"
            variante="contorno"
            disabled={lista.isFetchingNextPage}
            onClick={() => void lista.fetchNextPage()}
          >
            {t("acoes.carregar_mais")}
          </Botao>
        </div>
      )}
    </>
  );
}

/** Novo parecer: como não se altera depois de enviado, o diálogo mostra a prévia do texto antes de enviar (BB11). */
function NovoParecer({ kendocaId }: { kendocaId: string }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const { dojo } = useDojo();
  const idTipo = useId();
  const [tipo, setTipo] = useState<(typeof TIPOS)[number]>("feedback");
  const [texto, setTexto] = useState("");
  const [enviado, setEnviado] = useState(false);
  const limpo = texto.trim();

  return (
    <div className="flex max-w-md flex-col gap-3">
      <h3 className="font-bold">{t("ensino.pareceres.novo")}</h3>
      <div className="flex flex-col gap-1">
        <label htmlFor={idTipo} className="text-sm font-medium">
          {t("ensino.pareceres.tipo")}
        </label>
        <select
          id={idTipo}
          value={tipo}
          onChange={(evento) => {
            setTipo(evento.target.value as (typeof TIPOS)[number]);
          }}
          className="h-10 rounded-md border border-borda bg-superficie px-3 text-texto"
        >
          {TIPOS.map((opcao) => (
            <option key={opcao} value={opcao}>
              {t(`ensino.pareceres.tipos.${opcao}`)}
            </option>
          ))}
        </select>
      </div>
      <AreaDeTexto
        rotulo={t("ensino.pareceres.texto")}
        value={texto}
        maxLength={4000}
        onChange={(evento) => {
          setTexto(evento.target.value);
          setEnviado(false);
        }}
      />
      {enviado && (
        <p role="status" className="text-sm">
          {t("ensino.pareceres.enviado")}
        </p>
      )}
      <div>
        <Confirmar
          variante="primaria"
          rotulo={t("ensino.pareceres.enviar")}
          titulo={t("ensino.pareceres.confirmar_titulo", { tipo: t(`ensino.pareceres.tipos.${tipo}`) })}
          texto={limpo}
          desabilitado={limpo === ""}
          acao={async () => {
            await exigir(
              cliente.POST("/api/v1/dojos/{dojo_id}/kendocas/{kendoca_id}/pareceres", {
                params: { path: { dojo_id: dojo.id, kendoca_id: kendocaId } },
                body: { tipo, texto: limpo },
              }),
            );
            setTexto("");
            setEnviado(true);
            await consultas.invalidateQueries({ queryKey: ["pareceres", dojo.id, kendocaId] });
          }}
        />
      </div>
      <p className="text-sm text-texto-suave">{t("ensino.pareceres.aviso")}</p>
    </div>
  );
}

/**
 * Pareceres (decisão BB11): o kendoca lê os próprios; professor e gestor leem os do aluno que compartilhou com eles;
 * só o professor escreve. A ligação a uma sessão ou análise fica para as telas de resultado (F07-06).
 */
export function PareceresDojo() {
  const { t } = useTranslation();
  const { dojo, papeis, pode, desligada } = useDojo();
  const [aluno, setAluno] = useState("");
  const professor = pode("escrever_metas");
  const leAlunos = pode("ver_analises");
  if (!papeis.includes("kendoca") && desligada("ver_analises")) {
    return <SemFuncao desligada />;
  }
  return (
    <div className="flex flex-col gap-8">
      {papeis.includes("kendoca") && (
        <section className="flex flex-col gap-3">
          <h2 className="text-lg font-bold">{t("ensino.pareceres.seus")}</h2>
          <ListaDePareceres kendocaId={null} />
        </section>
      )}
      {leAlunos && (
        <section className="flex flex-col gap-3">
          <h2 className="text-lg font-bold">{t("ensino.pareceres.dos_alunos")}</h2>
          <EscolherAluno dojoId={dojo.id} valor={aluno} mudar={setAluno} />
          {aluno !== "" && (
            <>
              {professor && <NovoParecer key={`novo-${aluno}`} kendocaId={aluno} />}
              <ListaDePareceres key={aluno} kendocaId={aluno} />
            </>
          )}
        </section>
      )}
    </div>
  );
}
