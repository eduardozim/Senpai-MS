import { useId } from "react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router";

import type { components } from "../api/esquema";
import { lerDojoAtual } from "../dojo-atual";
import { dojosDoPerfil } from "../dojos";

/** Seletor do dojo no cabeçalho (decisão BB2): troca o dojo mantendo a aba, quando houver. */
export function SeletorDojo({ perfil }: { perfil: components["schemas"]["Perfil"] }) {
  const { t } = useTranslation();
  const id = useId();
  const local = useLocation();
  const navegar = useNavigate();
  const dojos = dojosDoPerfil(perfil);
  if (dojos.length === 0) {
    return null;
  }
  const rota = /^\/dojo\/([^/]+)(?:\/([^/]+))?/.exec(local.pathname);
  const naRota = rota?.[1];
  const aba = rota?.[2];
  const atual = naRota ?? lerDojoAtual() ?? "";
  const valor = dojos.some((dojo) => dojo.id === atual) ? atual : "";
  return (
    <div className="flex items-center gap-2">
      <label htmlFor={id} className="sr-only">
        {t("dojo.seletor")}
      </label>
      <select
        id={id}
        value={valor}
        onChange={(evento) => {
          const destino = `/dojo/${evento.target.value}${aba === undefined ? "" : `/${aba}`}`;
          void navegar(destino);
        }}
        className="h-9 rounded-md border border-borda bg-superficie px-2 text-sm text-texto"
      >
        {valor === "" && <option value="">{t("dojo.escolher")}</option>}
        {dojos.map((dojo) => (
          <option key={dojo.id} value={dojo.id}>
            {dojo.nome}
          </option>
        ))}
      </select>
    </div>
  );
}
