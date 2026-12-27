import { Botao, Estado } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { baixar } from "../../analise/exportar";
import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta, Campo } from "../../componentes/campo";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { campo, useEnvio } from "../../formulario";
import { CHAVE_LAB, resumir, type Fonte } from "../../laboratorio";
import { useFontes, useManifesto } from "./consultas";

const TIPOS: readonly Fonte["tipo"][] = ["youtube", "propria"];

/** Quantos vídeos podem treinar, o que bloqueia os outros e o manifesto em JSON (LD7), que só vai para o computador. */
function Resumo() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const id = useId();
  const manifesto = useManifesto();
  const { erro, enviando, executar } = useEnvio();
  const resumo = manifesto.data === undefined ? null : resumir(manifesto.data);

  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <h2 id={id} className="text-lg font-bold">
        {t("laboratorio.resumo.titulo")}
      </h2>
      {manifesto.isError ? (
        <FalhaAoCarregar erro={manifesto.error} tentar={() => void manifesto.refetch()} />
      ) : resumo === null ? (
        <Carregando />
      ) : resumo.total === 0 ? (
        <p className="text-sm text-texto-suave">{t("laboratorio.resumo.vazio")}</p>
      ) : (
        <>
          <p>
            <Estado tipo={resumo.podem > 0 ? "sucesso" : "atencao"}>
              {t("laboratorio.resumo.podem", { podem: resumo.podem, total: resumo.total })}
            </Estado>
          </p>
          {resumo.motivos.length > 0 && (
            <>
              <p className="text-sm text-texto-suave">{t("laboratorio.resumo.bloqueios")}</p>
              <ul className="list-disc pl-5 text-sm">
                {resumo.motivos.map(([motivo, n]) => (
                  <li key={motivo}>
                    {t("laboratorio.resumo.bloqueio", { motivo: t(`laboratorio.motivos.${motivo}`), n })}
                  </li>
                ))}
              </ul>
            </>
          )}
          <Alerta>{erro}</Alerta>
          <div className="flex flex-col items-start gap-1">
            <Botao
              type="button"
              variante="contorno"
              tamanho="pequeno"
              disabled={enviando}
              onClick={() =>
                void executar(async () => {
                  const atual = await exigir(cliente.GET("/api/v1/admin/laboratorio/manifesto"));
                  baixar(
                    `senpai-manifesto-laboratorio-${atual.gerado_em.slice(0, 10)}.json`,
                    `${JSON.stringify(atual, null, 2)}\n`,
                    "application/json",
                  );
                })
              }
            >
              {t("laboratorio.resumo.baixar")}
            </Botao>
            <p className="text-sm text-texto-suave">{t("laboratorio.resumo.manifesto")}</p>
          </div>
        </>
      )}
    </section>
  );
}

function CriarFonte() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const id = useId();
  const [tipo, setTipo] = useState<Fonte["tipo"]>("youtube");
  const [criada, setCriada] = useState<string | null>(null);
  const { erro, enviando, enviar } = useEnvio();

  const criar = async (dados: FormData, formulario: HTMLFormElement) => {
    setCriada(null);
    const fonte = await exigir(
      cliente.POST("/api/v1/admin/laboratorio/fontes", {
        body: { tipo, nome: campo(dados, "nome").trim(), endereco: campo(dados, "endereco").trim() || null },
      }),
    );
    formulario.reset();
    setCriada(fonte.nome);
    await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
  };

  return (
    <form
      aria-labelledby={`${id}-titulo`}
      className="flex max-w-md flex-col gap-3"
      onSubmit={(evento) => {
        const formulario = evento.currentTarget;
        enviar((dados) => criar(dados, formulario))(evento);
      }}
    >
      <h2 id={`${id}-titulo`} className="text-lg font-bold">
        {t("laboratorio.criar.titulo")}
      </h2>
      <p className="text-sm text-texto-suave">{t("laboratorio.criar.texto")}</p>
      <div className="flex flex-col gap-1">
        <label htmlFor={id} className="text-sm font-medium">
          {t("laboratorio.criar.tipo")}
        </label>
        <select
          id={id}
          value={tipo}
          onChange={(evento) => {
            setTipo(evento.target.value as Fonte["tipo"]);
          }}
          className="h-10 rounded-md border border-borda bg-superficie px-3 text-texto"
        >
          {TIPOS.map((opcao) => (
            <option key={opcao} value={opcao}>
              {t(`laboratorio.tipos.${opcao}`)}
            </option>
          ))}
        </select>
      </div>
      <Campo rotulo={t("laboratorio.criar.nome")} name="nome" required maxLength={200} />
      {tipo === "youtube" && (
        <Campo rotulo={t("laboratorio.criar.endereco")} name="endereco" type="url" maxLength={300} />
      )}
      <Alerta>{erro}</Alerta>
      {criada !== null && (
        <p role="status" className="text-sm">
          {t("laboratorio.criar.criada", { nome: criada })}
        </p>
      )}
      <div>
        <Botao type="submit" disabled={enviando}>
          {t("laboratorio.criar.botao")}
        </Botao>
      </div>
    </form>
  );
}

function ListaFontes() {
  const { t } = useTranslation();
  const id = useId();
  const fontes = useFontes();
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <h2 id={id} className="text-lg font-bold">
        {t("laboratorio.fontes.titulo")}
      </h2>
      {fontes.isPending ? (
        <Carregando />
      ) : fontes.isError ? (
        <FalhaAoCarregar erro={fontes.error} tentar={() => void fontes.refetch()} />
      ) : fontes.data.length === 0 ? (
        <p className="text-sm text-texto-suave">{t("laboratorio.fontes.vazio")}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {fontes.data.map((fonte) => (
            <li key={fonte.id} className="flex flex-col gap-1 rounded-md border border-borda p-3 text-sm">
              <Link to={`/admin/laboratorio/${fonte.id}`} className="font-medium underline">
                {fonte.nome}
              </Link>
              <span className="text-texto-suave">{t(`laboratorio.tipos.${fonte.tipo}`)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** Página inicial do laboratório: resumo, canais e gravações próprias. */
export function FontesLaboratorio() {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-bold">{t("laboratorio.titulo")}</h1>
        <p className="max-w-prose text-texto-suave">{t("laboratorio.texto")}</p>
      </div>
      <Resumo />
      <ListaFontes />
      <CriarFonte />
    </div>
  );
}
