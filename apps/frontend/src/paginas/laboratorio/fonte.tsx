import { Botao } from "@senpai/ui";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router";

import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import type { Fonte } from "../../laboratorio";
import { useFontes } from "./consultas";
import { CorrigirOuApagar } from "./corrigir";
import { Licencas } from "./licencas";
import { Videos } from "./videos";

/** Lê a fonte do endereço e desenha a página dela, ou o aviso de que ela não existe. */
export function ComFonte({ children }: { children: (fonte: Fonte) => ReactNode }) {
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
  if (fonte === undefined) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2">
        <h1 className="text-2xl font-bold">{t("laboratorio.fonte.ausente")}</h1>
        <Link to="/admin/laboratorio" className="text-sm underline">
          {t("laboratorio.fonte.voltar")}
        </Link>
      </div>
    );
  }
  return children(fonte);
}

/** Um canal ou conjunto de gravações próprias, com as licenças e os vídeos dele. */
export function FonteLaboratorio() {
  const { t } = useTranslation();
  return (
    <ComFonte>
      {(fonte) => (
        <div className="flex flex-col gap-8">
          <div className="flex flex-col items-start gap-1">
            <Link to="/admin/laboratorio" className="text-sm underline">
              {t("laboratorio.fonte.voltar")}
            </Link>
            <h1 className="text-2xl font-bold">{fonte.nome}</h1>
            <p className="text-sm text-texto-suave">{t(`laboratorio.tipos.${fonte.tipo}`)}</p>
            {fonte.endereco !== null && <p className="text-sm break-all text-texto-suave">{fonte.endereco}</p>}
            <CorrigirOuApagar fonte={fonte} />
            <Botao asChild className="mt-3">
              <Link to="importar">{t("laboratorio.importar.abrir")}</Link>
            </Botao>
          </div>
          <Licencas fonte={fonte} />
          <Videos fonte={fonte} />
        </div>
      )}
    </ComFonte>
  );
}
