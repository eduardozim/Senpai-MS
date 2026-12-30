import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";

import { BuscarNaInternet } from "./busca";
import { Caminhos, type Caminho } from "./caminhos";
import { PastaDeTreino } from "./pasta";
import { Resumo } from "./resumo";
import { Videos } from "./videos";

/**
 * Treinamento de IA: os dois caminhos dos vídeos, cada um em passos (LN1 a LN9), e o que serve aos dois. O caminho não
 * escolhido fica escondido, e não desmontado: trocar de cartão não para a análise nem perde a chave que está na tela.
 */
export function InicioLaboratorio() {
  const { t } = useTranslation();
  const [parametros] = useSearchParams();
  const [nomes, setNomes] = useState<ReadonlyMap<string, string>>(new Map());
  const caminho: Caminho = parametros.get("origem") === "internet" ? "internet" : "pasta";
  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-bold">{t("laboratorio.titulo")}</h1>
        <p className="max-w-prose text-texto-suave">{t("laboratorio.texto")}</p>
      </div>
      <Caminhos escolhido={caminho} />
      <PastaDeTreino aoNomear={setNomes} visivel={caminho === "pasta"} />
      <div hidden={caminho !== "internet"}>
        <BuscarNaInternet />
      </div>
      <Resumo />
      <Videos nomes={nomes} />
    </div>
  );
}
