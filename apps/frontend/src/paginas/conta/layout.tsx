import { cn } from "@senpai/ui";
import { useTranslation } from "react-i18next";
import { NavLink, Outlet } from "react-router";

import { useMenores } from "./consultas";

const ABAS = [
  { para: "/conta", chave: "conta.abas.perfil", fim: true },
  { para: "/conta/consentimentos", chave: "conta.abas.consentimentos", fim: false },
  { para: "/conta/compartilhamentos", chave: "conta.abas.compartilhamentos", fim: false },
  { para: "/conta/dados", chave: "conta.abas.dados", fim: false },
] as const;

/** Moldura da conta: título e abas. "Menores" só aparece para quem é responsável por alguém (decisão BB3). */
export function LayoutConta() {
  const { t } = useTranslation();
  const menores = useMenores();
  const abas = [
    ...ABAS,
    ...((menores.data?.length ?? 0) > 0 ? [{ para: "/conta/menores", chave: "conta.abas.menores", fim: false }] : []),
  ];

  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{t("conta.titulo")}</h1>
      <nav aria-label={t("conta.abas.rotulo")}>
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
      <Outlet />
    </div>
  );
}
