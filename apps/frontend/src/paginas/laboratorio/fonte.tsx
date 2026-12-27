import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router";

import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useFontes } from "./consultas";
import { Licencas } from "./licencas";
import { Videos } from "./videos";

/** Um canal ou conjunto de gravações próprias, com as licenças e os vídeos dele. */
export function FonteLaboratorio() {
  const { t } = useTranslation();
  const { fonteId } = useParams();
  const fontes = useFontes();
  if (fontes.isPending) {
    return <Carregando />;
  }
  if (fontes.isError) {
    return <FalhaAoCarregar erro={fontes.error} tentar={() => void fontes.refetch()} />;
  }
  const fonte = fontes.data.find((f) => f.id === fonteId);
  const voltar = (
    <Link to="/admin/laboratorio" className="text-sm underline">
      {t("laboratorio.fonte.voltar")}
    </Link>
  );
  if (fonte === undefined) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <h1 className="text-2xl font-bold">{t("laboratorio.fonte.ausente")}</h1>
        {voltar}
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col items-start gap-1">
        {voltar}
        <h1 className="text-2xl font-bold">{fonte.nome}</h1>
        <p className="text-sm text-texto-suave">{t(`laboratorio.tipos.${fonte.tipo}`)}</p>
        {fonte.endereco !== null && <p className="text-sm break-all text-texto-suave">{fonte.endereco}</p>}
      </div>
      <Licencas fonte={fonte} />
      <Videos fonte={fonte} />
    </div>
  );
}
