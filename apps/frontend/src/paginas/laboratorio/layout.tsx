import { useTranslation } from "react-i18next";
import { Outlet } from "react-router";

import { usePerfil } from "../../api/consultas";

/**
 * Laboratório de IA (F09-02b, #278; LD1): só para o administrador da plataforma. Quem não é vê "sem acesso" sem
 * chamar a API; a autorização continua no backend.
 */
export function LayoutLaboratorio() {
  const { t } = useTranslation();
  const { data: perfil } = usePerfil();
  if (perfil === undefined) {
    return null;
  }
  if (!perfil.administrador) {
    return (
      <div role="alert" className="flex flex-col gap-2">
        <h1 className="text-2xl font-bold">{t("laboratorio.sem_acesso.titulo")}</h1>
        <p className="text-texto-suave">{t("laboratorio.sem_acesso.texto")}</p>
      </div>
    );
  }
  return <Outlet />;
}
