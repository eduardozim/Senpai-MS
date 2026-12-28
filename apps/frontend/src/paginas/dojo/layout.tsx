import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, Outlet, useOutletContext, useParams } from "react-router";

import { exigir } from "../../api/cliente";
import { usePerfil } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { useNomePerfil } from "../../atribuicao";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { gravarDojoAtual, lerDojoAtual } from "../../dojo-atual";
import { dojosDoPerfil, temPermissao, type Permissao } from "../../dojos";

export interface ContextoDojo {
  dojo: components["schemas"]["DojoSaida"];
  /** Os papéis do próprio vínculo no dojo (vazio para o administrador sem vínculo). */
  papeis: string[];
  /** Algum dos papéis tem a permissão ligada (#281, etapa 4b). O administrador sem papel não tem nenhuma. */
  pode: (permissao: Permissao) => boolean;
  /** Tem a permissão com o alcance do gestor, ou é administrador da plataforma, que não depende dela. */
  gere: (permissao: Permissao) => boolean;
  /** É professor ou gestor e está sem a permissão: a tela diz que a função está desligada (PT6). */
  desligada: (permissao: Permissao) => boolean;
}

export const useDojo = () => useOutletContext<ContextoDojo>();

export const chaveDojo = (id: string) => ["dojo", id] as const;

/** `/dojo`: vai para o último dojo escolhido, ou para o primeiro; sem vínculo, avisa. */
export function EscolherDojo() {
  const { t } = useTranslation();
  const { data: perfil } = usePerfil();
  if (perfil === undefined) {
    return null;
  }
  const dojos = dojosDoPerfil(perfil);
  const ultimo = lerDojoAtual();
  const destino = dojos.find((dojo) => dojo.id === ultimo) ?? dojos.at(0);
  if (destino === undefined) {
    return <p className="text-texto-suave">{t("inicio.vinculos.vazio")}</p>;
  }
  return <Navigate to={`/dojo/${destino.id}`} replace />;
}

/**
 * Moldura do dojo (decisões BB2 e BB3): o dojo vem do endereço, e as telas dele estão no menu (#281). Quem não tem vínculo
 * (e não é administrador) vê "sem acesso" sem chamar a API; a autorização continua no backend.
 */
export function LayoutDojo() {
  const { t } = useTranslation();
  const nomePerfil = useNomePerfil();
  const { dojoId = "" } = useParams();
  const { cliente } = useSistema();
  const { data: perfil } = usePerfil();
  const temVinculo = perfil !== undefined && dojosDoPerfil(perfil).some((dojo) => dojo.id === dojoId);
  const permitido = temVinculo || perfil?.administrador === true;
  const dojo = useQuery({
    queryKey: chaveDojo(dojoId),
    queryFn: ({ signal }) =>
      exigir(cliente.GET("/api/v1/dojos/{dojo_id}", { params: { path: { dojo_id: dojoId } }, signal })),
    enabled: permitido,
  });

  useEffect(() => {
    if (temVinculo) {
      gravarDojoAtual(dojoId);
    }
  }, [dojoId, temVinculo]);

  if (perfil === undefined) {
    return null;
  }
  if (!permitido) {
    return (
      <div role="alert" className="flex flex-col gap-2">
        <h1 className="text-2xl font-bold">{t("dojo.sem_acesso.titulo")}</h1>
        <p className="text-texto-suave">{t("dojo.sem_acesso.texto")}</p>
      </div>
    );
  }
  if (dojo.isPending) {
    return <Carregando />;
  }
  if (dojo.isError) {
    return <FalhaAoCarregar erro={dojo.error} tentar={() => void dojo.refetch()} />;
  }

  const papeis = dojo.data.meus_papeis;
  const pode = (permissao: Permissao) => temPermissao(perfil, dojoId, permissao);
  const contexto: ContextoDojo = {
    dojo: dojo.data,
    papeis,
    pode,
    gere: (permissao) => perfil.administrador || temPermissao(perfil, dojoId, permissao, "gestor"),
    desligada: (permissao) => !pode(permissao) && papeis.some((papel) => papel !== "kendoca"),
  };

  return (
    <div className="flex max-w-6xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{dojo.data.nome}</h1>
          {papeis.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {papeis.map((papel) => (
                <span
                  key={papel}
                  className="rounded-full border border-borda bg-superficie px-2.5 py-0.5 text-xs font-medium text-texto-suave"
                >
                  {nomePerfil(papel, perfil.vinculos.find((v) => v.dojo_id === dojoId && v.papel === papel)?.perfil)}
                </span>
              ))}
            </div>
          )}
        </div>
      </div>
      <Outlet context={contexto} />
    </div>
  );
}
