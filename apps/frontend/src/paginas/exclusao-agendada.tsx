import { useTranslation } from "react-i18next";
import { Link, useLocation } from "react-router";

import { CLASSE_LINK, TelaPublica } from "../componentes/tela-publica";
import { useDatas } from "../datas";

/** Depois de agendar a exclusão (decisão BB7): a sessão terminou; o e-mail traz o link para cancelar. */
export function ExclusaoAgendada() {
  const { t } = useTranslation();
  const datas = useDatas();
  const estado = useLocation().state as { executar_em?: unknown } | null;
  const quando = typeof estado?.executar_em === "string" ? estado.executar_em : null;
  return (
    <TelaPublica
      rodape={
        <Link to="/entrar" className={CLASSE_LINK}>
          {t("entrar.titulo")}
        </Link>
      }
    >
      <section role="status" className="flex flex-col gap-3">
        <h1 className="text-2xl font-bold">{t("exclusao_agendada.titulo")}</h1>
        {quando !== null && <p>{t("exclusao_agendada.quando", { data: datas.instante(quando) })}</p>}
        <p className="text-texto-suave">{t("exclusao_agendada.texto")}</p>
      </section>
    </TelaPublica>
  );
}
