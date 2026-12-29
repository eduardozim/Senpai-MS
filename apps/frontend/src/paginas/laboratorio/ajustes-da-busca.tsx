import { Botao, Estado } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { Copy } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta, Campo } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { campo, useEnvio } from "../../formulario";
import { CHAVE_LAB, type Ajustes } from "../../laboratorio";
import { AreaDeTexto } from "../ensino/area-de-texto";
import { useAjustes, useRegulamentos } from "./consultas";

/** A chave do coletor aparece uma vez só, aqui; ela não vai para o cache das consultas (LM4). */
function Chave({ temChave, aoCriarChave }: { temChave: boolean; aoCriarChave: (nova: boolean) => void }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const [chave, setChave] = useState<string | null>(null);
  const [copia, setCopia] = useState<"copiada" | "nao_copiou" | null>(null);
  const { erro, enviando, executar } = useEnvio();
  const atualizar = () => consultas.invalidateQueries({ queryKey: CHAVE_LAB });
  const criar = async () => {
    const nova = await exigir(cliente.POST("/api/v1/admin/laboratorio/coletor/chave"));
    setCopia(null);
    setChave(nova.chave);
    aoCriarChave(true);
    await atualizar();
  };
  return (
    <div className="flex max-w-prose flex-col gap-2">
      <h4 className="font-bold">{t("laboratorio.chave.titulo")}</h4>
      <p className="text-texto-suave">{t("laboratorio.chave.texto")}</p>
      {chave !== null && (
        <div className="flex flex-col gap-2 rounded-md border border-borda bg-superficie p-4">
          <p role="status">
            <Estado tipo="atencao">{t("laboratorio.chave.uma_vez")}</Estado>
          </p>
          <code className="font-mono wrap-anywhere">{chave}</code>
          <div className="flex flex-wrap gap-2">
            <Botao
              type="button"
              variante="contorno"
              tamanho="pequeno"
              onClick={() =>
                void navigator.clipboard.writeText(chave).then(
                  () => {
                    setCopia("copiada");
                  },
                  () => {
                    setCopia("nao_copiou");
                  },
                )
              }
            >
              <Copy aria-hidden="true" className="size-4" />
              {t("laboratorio.chave.copiar")}
            </Botao>
            <Botao
              type="button"
              tamanho="pequeno"
              onClick={() => {
                setChave(null);
                aoCriarChave(false);
              }}
            >
              {t("laboratorio.chave.guardei")}
            </Botao>
          </div>
          {copia !== null && <p role="status">{t(`laboratorio.chave.${copia}`)}</p>}
          <p>{t("laboratorio.chave.como")}</p>
        </div>
      )}
      <Alerta>{erro}</Alerta>
      <div className="flex flex-wrap gap-2">
        {temChave ? (
          <>
            <Confirmar
              rotulo={t("laboratorio.chave.trocar")}
              titulo={t("laboratorio.chave.trocar_titulo")}
              texto={t("laboratorio.chave.trocar_texto")}
              acao={criar}
            />
            <Confirmar
              rotulo={t("laboratorio.chave.cancelar")}
              titulo={t("laboratorio.chave.cancelar_titulo")}
              texto={t("laboratorio.chave.cancelar_texto")}
              acao={async () => {
                await exigir(cliente.DELETE("/api/v1/admin/laboratorio/coletor/chave"));
                setChave(null);
                aoCriarChave(false);
                await atualizar();
              }}
            />
          </>
        ) : (
          <Botao type="button" tamanho="pequeno" disabled={enviando} onClick={() => void executar(criar)}>
            {t("laboratorio.chave.criar")}
          </Botao>
        )}
      </div>
    </div>
  );
}

function Consultas({ ajustes }: { ajustes: Ajustes }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const { erro, enviando, enviar } = useEnvio();
  const [salvo, setSalvo] = useState(false);
  return (
    <form
      className="flex max-w-prose flex-col gap-2"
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
      <h4 className="font-bold">{t("laboratorio.ajustes.consultas_titulo")}</h4>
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

function Regulamentos() {
  const { t } = useTranslation();
  const datas = useDatas();
  const regulamentos = useRegulamentos();
  return (
    <div className="flex max-w-prose flex-col gap-2">
      <h4 className="font-bold">{t("laboratorio.regulamentos.titulo")}</h4>
      <p className="text-texto-suave">{t("laboratorio.regulamentos.texto")}</p>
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
    </div>
  );
}

/** Chave, consultas e regulamentos, recolhidos (LM1); abertos enquanto falta a chave ou ela está na tela. */
export function AjustesDaBusca({
  temChave,
  abrir,
  aoCriarChave,
}: {
  temChave: boolean;
  abrir: boolean;
  aoCriarChave: (nova: boolean) => void;
}) {
  const { t } = useTranslation();
  const ajustes = useAjustes();
  return (
    <details open={abrir}>
      <summary className="cursor-pointer font-medium">{t("laboratorio.ajustes.titulo")}</summary>
      <div className="mt-3 flex flex-col gap-6 text-sm">
        <Chave temChave={temChave} aoCriarChave={aoCriarChave} />
        {ajustes.isPending ? (
          <Carregando />
        ) : ajustes.isError ? (
          <FalhaAoCarregar erro={ajustes.error} tentar={() => void ajustes.refetch()} />
        ) : (
          <Consultas ajustes={ajustes.data} />
        )}
        <Regulamentos />
      </div>
    </details>
  );
}
