import { useId } from "react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router";

import type { components } from "../api/esquema";
import { lerDojoAtual } from "../dojo-atual";
import { dojosDoPerfil } from "../dojos";
import { dojoDoMenu } from "../menu";

/** Seletor do dojo no cabeçalho (decisão BB2): troca o dojo mantendo a tela, quando houver. */
export function SeletorDojo({ perfil }: { perfil: components["schemas"]["Perfil"] }) {
  const { t } = useTranslation();
  const id = useId();
  const local = useLocation();
  const navegar = useNavigate();
  const dojos = dojosDoPerfil(perfil);
  if (dojos.length === 0) {
    return null;
  }
  const rota = /^\/dojo\/([^/]+)(?:\/((?:lutas|treinos)\/[^/]+|[^/]+))?/.exec(local.pathname);
  // "lutas/nova" e parecidos são uma tela só; o ID de uma análise não vale em outro dojo e fica de fora.
  const aba = rota?.[2];
  // Fora de um dojo, mostra o mesmo a que o menu leva (#281). Num dojo sem acesso, fica vazio, para dar a escolher.
  const atual = rota?.[1] ?? dojoDoMenu(perfil, local.pathname, lerDojoAtual()) ?? "";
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
