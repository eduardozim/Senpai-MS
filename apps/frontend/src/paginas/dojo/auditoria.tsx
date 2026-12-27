import { useTranslation } from "react-i18next";
import { Navigate } from "react-router";

import { usePerfil } from "../../api/consultas";
import { useDojo } from "./layout";

/** O endereço antigo da auditoria do dojo (AU9): o administrador vai para a da plataforma, já filtrada. */
export function AuditoriaDojo() {
  const { t } = useTranslation();
  const { data: perfil } = usePerfil();
  const { dojo } = useDojo();
  if (perfil?.administrador === true) {
    return <Navigate to={`/admin/auditoria?dojo=${dojo.id}`} replace />;
  }
  return (
    <div role="alert" className="flex flex-col gap-2">
      <h2 className="text-lg font-bold">{t("admin.sem_acesso.titulo")}</h2>
      <p className="text-texto-suave">{t("admin.sem_acesso.texto")}</p>
    </div>
  );
}
