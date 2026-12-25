import { cn } from "@senpai/ui";
import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, NavLink, Outlet, useOutletContext, useParams } from "react-router";

import { exigir } from "../../api/cliente";
import { usePerfil } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { gravarDojoAtual, lerDojoAtual } from "../../dojo-atual";
import { dojosDoPerfil } from "../../dojos";

export interface ContextoDojo {
  dojo: components["schemas"]["DojoSaida"];
  /** Gestor do dojo ou administrador da plataforma: gerencia membros, convites e auditoria. */
  gerencia: boolean;
  /** Professor (ou quem gerencia): vê os membros e convida kendocas. */
  ensina: boolean;
  /** Os papéis do próprio vínculo no dojo (vazio para o administrador sem vínculo). */
  papeis: string[];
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
 * Moldura do dojo (decisões BB2 e BB3): o dojo vem do endereço; as abas dependem dos papéis. Quem não tem vínculo
 * (e não é administrador) vê "sem acesso" sem chamar a API; a autorização continua no backend.
 */
export function LayoutDojo() {
  const { t } = useTranslation();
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
  const gerencia = papeis.includes("gestor") || perfil.administrador;
  const ensina = gerencia || papeis.includes("professor");
  const base = `/dojo/${dojoId}`;
  const abas = [
    { para: base, chave: "dojo.abas.geral", fim: true, mostrar: true },
    { para: `${base}/membros`, chave: "dojo.abas.membros", fim: false, mostrar: ensina },
    { para: `${base}/convites`, chave: "dojo.abas.convites", fim: false, mostrar: ensina },
    { para: `${base}/auditoria`, chave: "dojo.abas.auditoria", fim: false, mostrar: gerencia },
    // Ensino (F07-04c): só para quem tem vínculo; o backend não abre o ensino ao administrador sem vínculo.
    { para: `${base}/atividades`, chave: "dojo.abas.atividades", fim: false, mostrar: papeis.length > 0 },
    { para: `${base}/metas`, chave: "dojo.abas.metas", fim: false, mostrar: papeis.length > 0 },
    { para: `${base}/pareceres`, chave: "dojo.abas.pareceres", fim: false, mostrar: papeis.length > 0 },
    // Análise (F07-05b, decisão DD6): só o kendoca cria sessões e análises.
    { para: `${base}/lutas/nova`, chave: "dojo.abas.nova_luta", fim: false, mostrar: papeis.includes("kendoca") },
    // Luta ao vivo (F08-06b, V1): também só o kendoca.
    { para: `${base}/lutas/ao-vivo`, chave: "dojo.abas.ao_vivo", fim: false, mostrar: papeis.includes("kendoca") },
    { para: `${base}/treinos/novo`, chave: "dojo.abas.novo_treino", fim: false, mostrar: papeis.includes("kendoca") },
    // Histórico (F07-06b, EE4; F07-07b, FF5): o kendoca vê as próprias; professor e gestor, as de quem compartilhou.
    {
      para: `${base}/analises`,
      chave: "dojo.abas.analises",
      fim: false,
      mostrar: papeis.includes("kendoca") || papeis.includes("professor") || papeis.includes("gestor"),
    },
    // Painel (F07-07c, FF6): os mesmos papéis do histórico.
    {
      para: `${base}/desempenho`,
      chave: "dojo.abas.desempenho",
      fim: false,
      mostrar: papeis.includes("kendoca") || papeis.includes("professor") || papeis.includes("gestor"),
    },
  ].filter((aba) => aba.mostrar);
  const contexto: ContextoDojo = { dojo: dojo.data, gerencia, ensina, papeis };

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
                  {t(`papeis.${papel}`)}
                </span>
              ))}
            </div>
          )}
        </div>
      </div>
      {abas.length > 1 && (
        <nav aria-label={t("dojo.abas.rotulo")} className="overflow-x-auto">
          <ul className="flex flex-wrap gap-1 border-b border-borda">
            {abas.map((aba) => (
              <li key={aba.para}>
                <NavLink
                  to={aba.para}
                  end={aba.fim}
                  className={({ isActive }) =>
                    cn(
                      "-mb-px inline-block rounded-t-sm border-b-2 px-3 py-2.5 text-sm transition-colors",
                      "focus-visible:outline-2 focus-visible:outline-secundaria",
                      isActive
                        ? "border-aka bg-superficie/60 font-semibold text-texto"
                        : "border-transparent text-texto-suave hover:bg-superficie/40 hover:text-texto",
                    )
                  }
                >
                  {t(aba.chave)}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      )}
      <Outlet context={contexto} />
    </div>
  );
}
