import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import type { Tarefa } from "../../analise/envio";
import { abrirSocket, acompanharTarefa, type SocketLike } from "../../analise/tarefa";
import { Confirmar } from "../../componentes/confirmar";
import { mensagemErro } from "../../erros";
import { caminhoResultado } from "./caminhos";

/**
 * Correção de Aka e Shiro (F07-06c, #150; decisão EE3): o titular pede uma análise nova da mesma luta com os lados
 * trocados; a original fica como está. A chave de idempotência vale para a tela aberta: repetir devolve a mesma
 * tarefa. O andamento vem pelo WebSocket, com consulta de reserva, até o link para a análise nova.
 */
export function CorrigirLados({
  dojoId,
  analiseId,
  invertida,
}: {
  dojoId: string;
  analiseId: string;
  invertida: boolean;
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const chave = useRef(crypto.randomUUID());
  const [tarefa, setTarefa] = useState<Tarefa | null>(null);
  const [falha, setFalha] = useState<string | null>(null);
  const tarefaId = tarefa?.id ?? null;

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
      aoMudar: (atual) => {
        if (vivo) {
          setTarefa(atual);
        }
      },
      aoFalhar: (erro) => {
        if (vivo) {
          setFalha(mensagemErro(t, erro));
        }
      },
    });
    return () => {
      vivo = false;
      parar();
    };
  }, [tarefaId, dojoId, cliente, t]);

  let situacao: string | null = null;
  if (tarefa !== null) {
    if (tarefa.situacao === "falhou") {
      const codigo = tarefa.erro ?? "erro-interno";
      situacao = t(`analise.erros_tarefa.${codigo}`, { defaultValue: t("analise.erros_tarefa.generico") });
    } else {
      situacao = t(`analise.tarefa.${tarefa.situacao}`);
    }
  }

  return (
    <section
      className="flex flex-col gap-2 rounded-md border border-borda p-3 text-sm"
      aria-labelledby="correcao-titulo"
    >
      <h3 id="correcao-titulo" className="font-medium">
        {t("resultado.correcao.titulo")}
      </h3>
      <p className="text-texto-suave">
        {t(invertida ? "resultado.correcao.texto_desfazer" : "resultado.correcao.texto")}
      </p>
      {tarefa === null ? (
        <div>
          <Confirmar
            rotulo={t("resultado.correcao.botao")}
            titulo={t("resultado.correcao.confirmar_titulo")}
            texto={t("resultado.correcao.confirmar_texto")}
            acao={async () => {
              const pedida = (await exigir(
                cliente.POST("/api/v1/dojos/{dojo_id}/analises/{analise_id}/correcoes", {
                  params: {
                    path: { dojo_id: dojoId, analise_id: analiseId },
                    header: { "Idempotency-Key": chave.current },
                  },
                  body: { tipo: "inverter_aka_shiro" },
                }),
              )) as Tarefa;
              setTarefa(pedida);
            }}
          />
        </div>
      ) : (
        <p role="status">{situacao}</p>
      )}
      {falha !== null && <p role="alert">{falha}</p>}
      {tarefa?.situacao === "concluida" && tarefa.analise_id !== null && (
        <p>
          <Link to={caminhoResultado(dojoId, tarefa.analise_id)} className="underline">
            {t("resultado.correcao.ver_nova")}
          </Link>
        </p>
      )}
    </section>
  );
}
