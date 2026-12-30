import { Botao, Estado } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta, Campo } from "../../componentes/campo";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { campo, useEnvio } from "../../formulario";
import { CHAVE_LAB, type Ajustes } from "../../laboratorio";
import { AreaDeTexto } from "../ensino/area-de-texto";
import { useAjustes, useRegulamentos } from "./consultas";

function Formulario({ ajustes }: { ajustes: Ajustes }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const { erro, enviando, enviar } = useEnvio();
  const [salvo, setSalvo] = useState(false);
  return (
    <form
      className="mt-3 flex max-w-prose flex-col gap-2"
      onChange={() => {
        setSalvo(false);
      }}
      onSubmit={enviar(async (dados) => {
        setSalvo(false);
        const linhas = campo(dados, "consultas")
          .split("\n")
          .map((linha) => linha.trim())
          .filter((linha) => linha !== "");
        await exigir(
          cliente.PUT("/api/v1/admin/laboratorio/ajustes", {
            // Os limites do download ficam como estão: eles entram na tela junto com ele (LM8).
            body: { ...ajustes, consultas: [...new Set(linhas)], resultados: Number(campo(dados, "resultados")) },
          }),
        );
        await consultas.invalidateQueries({ queryKey: [...CHAVE_LAB, "ajustes"] });
        setSalvo(true);
      })}
    >
      <AreaDeTexto
        rotulo={t("laboratorio.ajustes.consultas")}
        name="consultas"
        rows={8}
        required
        defaultValue={ajustes.consultas.join("\n")}
      />
      <Campo
        rotulo={t("laboratorio.ajustes.resultados")}
        name="resultados"
        type="number"
        min={1}
        max={50}
        required
        defaultValue={ajustes.resultados}
        className="w-24"
      />
      <Alerta>{erro}</Alerta>
      {salvo && (
        <p role="status">
          <Estado tipo="sucesso">{t("laboratorio.ajustes.salvo")}</Estado>
        </p>
      )}
      <div>
        <Botao type="submit" variante="contorno" tamanho="pequeno" disabled={enviando}>
          {t("laboratorio.ajustes.salvar")}
        </Botao>
      </div>
    </form>
  );
}

/** O que procurar e quantos vídeos por busca, recolhido junto do botão de buscar (LN6). */
export function Consultas() {
  const { t } = useTranslation();
  const ajustes = useAjustes();
  return (
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">{t("laboratorio.ajustes.titulo")}</summary>
      {ajustes.isPending ? (
        <Carregando />
      ) : ajustes.isError ? (
        <FalhaAoCarregar erro={ajustes.error} tentar={() => void ajustes.refetch()} />
      ) : (
        <Formulario ajustes={ajustes.data} />
      )}
    </details>
  );
}

/** A conferência dos documentos oficiais, recolhida no fim (LN6). */
export function Regulamentos() {
  const { t } = useTranslation();
  const datas = useDatas();
  const regulamentos = useRegulamentos();
  return (
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">{t("laboratorio.regulamentos.titulo")}</summary>
      <p className="mt-3 mb-2 max-w-prose text-texto-suave">{t("laboratorio.regulamentos.texto")}</p>
      {regulamentos.isPending ? (
        <Carregando />
      ) : regulamentos.isError ? (
        <FalhaAoCarregar erro={regulamentos.error} tentar={() => void regulamentos.refetch()} />
      ) : regulamentos.data.length === 0 ? (
        <p>{t("laboratorio.regulamentos.vazio")}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {regulamentos.data.map((item) => (
            <li key={item.codigo}>
              <p className="font-medium">{t(`laboratorio.regulamentos.${item.codigo}`)}</p>
              <p>
                <Estado tipo={item.mudou_em === null ? "sucesso" : "atencao"}>
                  {item.mudou_em === null
                    ? t("laboratorio.regulamentos.igual", { data: datas.instante(item.conferido_em) })
                    : t("laboratorio.regulamentos.mudou", { data: datas.instante(item.mudou_em) })}
                </Estado>
              </p>
            </li>
          ))}
        </ul>
      )}
    </details>
  );
}
