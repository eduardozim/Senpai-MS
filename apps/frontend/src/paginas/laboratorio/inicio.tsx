import { useState } from "react";
import { useTranslation } from "react-i18next";

import { Autorizacoes } from "./autorizacoes";
import { BuscarNaInternet } from "./busca";
import { PastaDeTreino } from "./pasta";
import { Resumo } from "./resumo";
import { Videos } from "./videos";

/** Treinamento de IA: a pasta e a extração das poses, a busca na internet, o resumo, os vídeos e as confirmações. */
export function InicioLaboratorio() {
  const { t } = useTranslation();
  const [nomes, setNomes] = useState<ReadonlyMap<string, string>>(new Map());
  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-bold">{t("laboratorio.titulo")}</h1>
        <p className="max-w-prose text-texto-suave">{t("laboratorio.texto")}</p>
      </div>
      <PastaDeTreino aoNomear={setNomes} />
      <BuscarNaInternet />
      <Resumo />
      <Videos nomes={nomes} />
      <Autorizacoes />
    </div>
  );
}
