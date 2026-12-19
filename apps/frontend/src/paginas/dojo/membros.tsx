import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { CHAVE_PERFIL } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { PAPEIS } from "../../dojos";
import { useDojo } from "./layout";

type Membro = components["schemas"]["MembroSaida"];

function AcoesDoMembro({
  membro,
  recarregar,
}: {
  membro: Membro & { vinculo_id: string };
  recarregar: () => Promise<void>;
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const { dojo } = useDojo();
  const id = useId();
  const [papel, setPapel] = useState(membro.papel);
  const caminho = { params: { path: { dojo_id: dojo.id, vinculo_id: membro.vinculo_id } } };
  return (
    <div className="flex flex-wrap items-center gap-2">
      <label htmlFor={id} className="sr-only">
        {t("dojo.membros.novo_papel", { nome: membro.nome })}
      </label>
      <select
        id={id}
        value={papel}
        onChange={(evento) => {
          setPapel(evento.target.value as (typeof PAPEIS)[number]);
        }}
        className="h-9 rounded-md border border-borda bg-superficie px-2 text-sm text-texto"
      >
        {PAPEIS.map((opcao) => (
          <option key={opcao} value={opcao}>
            {t(`papeis.${opcao}`)}
          </option>
        ))}
      </select>
      <Confirmar
        rotulo={t("dojo.membros.trocar")}
        titulo={t("dojo.membros.trocar_titulo", { nome: membro.nome, papel: t(`papeis.${papel}`) })}
        texto={t("dojo.membros.trocar_texto")}
        desabilitado={papel === membro.papel}
        acao={async () => {
          await exigir(
            cliente.PATCH("/api/v1/dojos/{dojo_id}/vinculos/{vinculo_id}", {
              ...caminho,
              body: { papel },
            }),
          );
          await recarregar();
        }}
      />
      <Confirmar
        rotulo={t("dojo.membros.encerrar")}
        titulo={t("dojo.membros.encerrar_titulo", { nome: membro.nome })}
        texto={t("dojo.membros.encerrar_texto")}
        acao={async () => {
          await exigir(cliente.DELETE("/api/v1/dojos/{dojo_id}/vinculos/{vinculo_id}", caminho));
          await recarregar();
        }}
      />
    </div>
  );
}

/**
 * Membros ativos (decisão BB10). O professor vê nome e graduação; gestor e administrador veem também os metadados
 * e trocam o papel (o servidor encerra o vínculo e cria outro) ou encerram o vínculo, sempre com confirmação.
 */
export function MembrosDojo() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const datas = useDatas();
  const { dojo, gerencia } = useDojo();
  const chave = ["membros", dojo.id];
  const membros = useQuery({
    queryKey: chave,
    queryFn: ({ signal }) =>
      exigir(cliente.GET("/api/v1/dojos/{dojo_id}/membros", { params: { path: { dojo_id: dojo.id } }, signal })),
  });
  const recarregar = async () => {
    await consultas.invalidateQueries({ queryKey: chave });
    await consultas.invalidateQueries({ queryKey: CHAVE_PERFIL });
  };

  if (membros.isPending) {
    return <Carregando />;
  }
  if (membros.isError) {
    return <FalhaAoCarregar erro={membros.error} tentar={() => void membros.refetch()} />;
  }
  if (membros.data.length === 0) {
    return <p className="text-texto-suave">{t("dojo.membros.vazio")}</p>;
  }
  return (
    <ul className="flex flex-col gap-2">
      {membros.data.map((membro, indice) => (
        <li
          key={membro.vinculo_id ?? `${membro.nome}-${String(indice)}`}
          className="flex flex-col gap-2 rounded-md border border-borda p-3 text-sm"
        >
          <p className="font-medium">
            {membro.graduacao === null
              ? membro.nome
              : t("conta.compartilhamentos.pessoa", { nome: membro.nome, graduacao: membro.graduacao })}
          </p>
          <p className="text-texto-suave">
            {membro.desde === null
              ? t(`papeis.${membro.papel}`)
              : t("inicio.vinculos.item", { papel: t(`papeis.${membro.papel}`), data: datas.dia(membro.desde) })}
          </p>
          {gerencia && typeof membro.vinculo_id === "string" && (
            <AcoesDoMembro membro={{ ...membro, vinculo_id: membro.vinculo_id }} recarregar={recarregar} />
          )}
        </li>
      ))}
    </ul>
  );
}
