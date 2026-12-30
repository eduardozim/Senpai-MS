import { Botao, Estado } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta, Campo } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { campo, useEnvio } from "../../formulario";
import { CHAVE_LAB, enderecoDoCanal, GARANTIAS, hojeEmSaoPaulo, type Canal } from "../../laboratorio";
import { useNumeros } from "../../numeros";
import { useCanais } from "./consultas";
import { Passo } from "./passo";

const POR_VEZ = 10;

/** As quatro garantias, uma a uma, com onde está o documento e a validade, se houver (LM2). */
function Autorizar({ canal, aoTerminar }: { canal: Canal; aoTerminar: () => void }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const id = useId();
  const [marcadas, setMarcadas] = useState<ReadonlySet<string>>(new Set());
  const { erro, enviando, enviar } = useEnvio();
  const titulo = useRef<HTMLHeadingElement>(null);
  // O botão que abriu o formulário some: o foco vai para o título dele.
  useEffect(() => {
    titulo.current?.focus();
  }, []);
  return (
    <form
      aria-labelledby={id}
      className="flex max-w-prose flex-col gap-3 rounded-md border border-borda bg-superficie p-4"
      onSubmit={enviar(async (dados) => {
        const ate = campo(dados, "vale_ate");
        await exigir(
          cliente.POST("/api/v1/admin/laboratorio/canais/{canal_id}/autorizar", {
            params: { path: { canal_id: canal.id } },
            body: {
              permite_treino: true,
              permite_comercial: true,
              sem_menores: true,
              filmados_autorizaram: true,
              vale_ate: ate === "" ? null : ate,
              referencia: campo(dados, "referencia"),
            },
          }),
        );
        await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
        aoTerminar();
      })}
    >
      <h4 id={id} ref={titulo} tabIndex={-1} className="font-bold wrap-anywhere">
        {t("laboratorio.canais.autorizar_titulo", { nome: canal.nome })}
      </h4>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1">{t("laboratorio.canais.garantias")}</legend>
        {GARANTIAS.map((garantia) => (
          <label key={garantia} className="flex items-start gap-2">
            <input
              type="checkbox"
              className="mt-1"
              checked={marcadas.has(garantia)}
              onChange={({ currentTarget: { checked } }) => {
                const novas = new Set(marcadas);
                if (checked) {
                  novas.add(garantia);
                } else {
                  novas.delete(garantia);
                }
                setMarcadas(novas);
              }}
            />
            <span>{t(`laboratorio.garantias.${garantia}`)}</span>
          </label>
        ))}
      </fieldset>
      <Campo
        rotulo={t("laboratorio.canais.referencia")}
        name="referencia"
        required
        maxLength={200}
        autoComplete="off"
      />
      <p className="text-texto-suave">{t("laboratorio.canais.referencia_ajuda")}</p>
      <Campo rotulo={t("laboratorio.canais.vale_ate")} name="vale_ate" type="date" min={hojeEmSaoPaulo()} />
      <Alerta>{erro}</Alerta>
      <div className="flex flex-wrap gap-2">
        <Botao type="submit" disabled={enviando || marcadas.size < GARANTIAS.length}>
          {t("laboratorio.canais.confirmar")}
        </Botao>
        <Botao type="button" variante="fantasma" onClick={aoTerminar}>
          {t("acoes.voltar")}
        </Botao>
      </div>
    </form>
  );
}

function Exemplos({ canal }: { canal: Canal }) {
  const { t } = useTranslation();
  const { decimal } = useNumeros();
  if (canal.exemplos.length === 0) {
    return null;
  }
  return (
    <div>
      <p>{t("laboratorio.canais.exemplos")}</p>
      <ul className="list-disc pl-5">
        {canal.exemplos.map((video) => (
          <li key={video.youtube_id} className="wrap-anywhere">
            <a
              href={`https://www.youtube.com/watch?v=${encodeURIComponent(video.youtube_id)}`}
              target="_blank"
              rel="noreferrer"
              className="underline"
            >
              {video.titulo}
            </a>
            {video.duracao_s !== null && (
              <span className="text-texto-suave">
                {" "}
                {t("laboratorio.canais.duracao", { minutos: decimal(video.duracao_s / 60, 1) })}
              </span>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Decisao({ canal }: { canal: Canal }) {
  const { t } = useTranslation();
  const datas = useDatas();
  if (canal.situacao === "aguardando") {
    return null;
  }
  if (canal.situacao === "rejeitado") {
    return (
      <p>
        <Estado tipo="erro">{t("laboratorio.canais.rejeitado", { data: datas.dia(canal.decidido_em) })}</Estado>
      </p>
    );
  }
  return (
    <p>
      <Estado tipo={canal.pode_baixar ? "sucesso" : "atencao"}>
        {!canal.pode_baixar
          ? t("laboratorio.canais.sem_validade")
          : canal.vale_ate === null
            ? t("laboratorio.canais.autorizado")
            : t("laboratorio.canais.autorizado_ate", { data: datas.dia(`${canal.vale_ate}T12:00:00`) })}
      </Estado>
    </p>
  );
}

function ItemCanal({ canal }: { canal: Canal }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const [autorizando, setAutorizando] = useState(false);
  const { situacao } = canal;
  return (
    <li className="flex flex-col gap-2 rounded-md border border-borda p-3 text-sm">
      <h4 className="font-medium wrap-anywhere">{canal.nome}</h4>
      <p>
        <a href={enderecoDoCanal(canal)} target="_blank" rel="noreferrer" className="underline">
          {t("laboratorio.canais.abrir", { nome: canal.nome })}
        </a>
      </p>
      <Decisao canal={canal} />
      {canal.youtube_id === null && (
        <p>
          <Estado tipo="atencao">{t("laboratorio.canais.sem_id")}</Estado>
        </p>
      )}
      {situacao === "aguardando" && <Exemplos canal={canal} />}
      {situacao === "autorizado" && (
        <p className="text-texto-suave">{t("laboratorio.canais.videos", { n: canal.novos + canal.baixados })}</p>
      )}
      {autorizando ? (
        <Autorizar
          canal={canal}
          aoTerminar={() => {
            setAutorizando(false);
          }}
        />
      ) : (
        <div className="flex flex-wrap gap-2">
          {canal.youtube_id !== null && (
            <Botao
              type="button"
              tamanho="pequeno"
              variante={situacao === "aguardando" ? "primaria" : "contorno"}
              onClick={() => {
                setAutorizando(true);
              }}
            >
              {t(situacao === "autorizado" ? "laboratorio.canais.renovar" : "laboratorio.canais.autorizar")}
            </Botao>
          )}
          {situacao !== "rejeitado" && (
            <Confirmar
              rotulo={t("laboratorio.canais.rejeitar")}
              titulo={t("laboratorio.canais.rejeitar_titulo", { nome: canal.nome })}
              texto={t(
                situacao === "autorizado"
                  ? "laboratorio.canais.rejeitar_autorizado"
                  : "laboratorio.canais.rejeitar_texto",
              )}
              acao={async () => {
                await exigir(
                  cliente.POST("/api/v1/admin/laboratorio/canais/{canal_id}/rejeitar", {
                    params: { path: { canal_id: canal.id } },
                  }),
                );
                await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
              }}
            />
          )}
        </div>
      )}
    </li>
  );
}

function IncluirCanal() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const { erro, enviando, enviar } = useEnvio();
  const [endereco, setEndereco] = useState("");
  const [incluido, setIncluido] = useState<string | null>(null);
  return (
    <form
      className="flex max-w-prose flex-col gap-2 text-sm"
      onSubmit={enviar(async () => {
        setIncluido(null);
        const canal = await exigir(cliente.POST("/api/v1/admin/laboratorio/canais", { body: { endereco } }));
        setEndereco("");
        setIncluido(canal.nome);
        await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
      })}
    >
      <Campo
        rotulo={t("laboratorio.canais.incluir_rotulo")}
        value={endereco}
        onChange={(evento) => {
          setEndereco(evento.currentTarget.value);
        }}
        required
        maxLength={300}
        inputMode="url"
        autoComplete="off"
      />
      <p className="text-texto-suave">{t("laboratorio.canais.incluir_ajuda")}</p>
      <Alerta>{erro}</Alerta>
      {incluido !== null && (
        <p role="status">
          <Estado tipo="sucesso">{t("laboratorio.canais.incluido", { nome: incluido })}</Estado>
        </p>
      )}
      <div>
        <Botao type="submit" variante="contorno" tamanho="pequeno" disabled={enviando}>
          {t("laboratorio.canais.incluir")}
        </Botao>
      </div>
    </form>
  );
}

/** Passo 3: os canais que esperam decisão, a inclusão pelo link (LH1) e os já decididos. */
export function Canais({ emUso, buscando, atual }: { emUso: boolean; buscando: boolean; atual: boolean }) {
  const { t } = useTranslation();
  const canais = useCanais(emUso, buscando);
  const [quantos, setQuantos] = useState(POR_VEZ);
  const titulo = t("laboratorio.canais.titulo");
  if (canais.data === undefined) {
    return (
      <Passo n={3} titulo={titulo}>
        {canais.isError ? <FalhaAoCarregar erro={canais.error} tentar={() => void canais.refetch()} /> : <Carregando />}
      </Passo>
    );
  }
  // Do mais antigo para o mais novo: um canal que chega durante a busca entra no fim, sem deslocar um formulário aberto.
  const esperando = canais.data.filter((c) => c.situacao === "aguardando").reverse();
  const decididos = canais.data.filter((c) => c.situacao !== "aguardando");
  return (
    <Passo
      n={3}
      titulo={titulo}
      atual={atual}
      motivo={canais.data.length === 0 ? t("laboratorio.canais.nenhum") : undefined}
      situacao={
        canais.data.length > 0 && (
          <Estado tipo={esperando.length > 0 ? "atencao" : "sucesso"}>
            {t("laboratorio.canais.esperando", { n: esperando.length })}
          </Estado>
        )
      }
    >
      {esperando.length > 0 && (
        <ul className="flex flex-col gap-2">
          {esperando.slice(0, quantos).map((canal) => (
            <ItemCanal key={canal.id} canal={canal} />
          ))}
        </ul>
      )}
      {esperando.length > quantos && (
        <div>
          <Botao
            type="button"
            variante="contorno"
            tamanho="pequeno"
            onClick={() => {
              setQuantos(quantos + POR_VEZ);
            }}
          >
            {t("laboratorio.canais.mais")}
          </Botao>
        </div>
      )}
      <IncluirCanal />
      {decididos.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer font-medium">
            {t("laboratorio.canais.decididos", { n: decididos.length })}
          </summary>
          <ul className="mt-2 flex flex-col gap-2">
            {decididos.map((canal) => (
              <ItemCanal key={canal.id} canal={canal} />
            ))}
          </ul>
        </details>
      )}
    </Passo>
  );
}
