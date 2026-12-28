import { Botao, Estado } from "@senpai/ui";
import { useId } from "react";
import { useTranslation } from "react-i18next";

import { baixar } from "../../analise/exportar";
import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Alerta } from "../../componentes/campo";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useEnvio } from "../../formulario";
import { resumir } from "../../laboratorio";
import { useManifesto } from "./consultas";

/** Quantos vídeos podem treinar, o que bloqueia os outros e o manifesto em JSON (LD7), que só vai para o computador. */
export function Resumo() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const id = useId();
  const manifesto = useManifesto();
  const { erro, enviando, executar } = useEnvio();
  const resumo = manifesto.data === undefined ? null : resumir(manifesto.data);

  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <h2 id={id} className="text-lg font-bold">
        {t("laboratorio.resumo.titulo")}
      </h2>
      {manifesto.isError ? (
        <FalhaAoCarregar erro={manifesto.error} tentar={() => void manifesto.refetch()} />
      ) : resumo === null ? (
        <Carregando />
      ) : resumo.total === 0 ? (
        <p className="text-sm text-texto-suave">{t("laboratorio.resumo.vazio")}</p>
      ) : (
        <>
          <p>
            <Estado tipo={resumo.podem > 0 ? "sucesso" : "atencao"}>
              {t("laboratorio.resumo.podem", { podem: resumo.podem, total: resumo.total })}
            </Estado>
          </p>
          {resumo.motivos.length > 0 && (
            <>
              <p className="text-sm text-texto-suave">{t("laboratorio.resumo.bloqueios")}</p>
              <ul className="list-disc pl-5 text-sm">
                {resumo.motivos.map(([motivo, n]) => (
                  <li key={motivo}>
                    {t("laboratorio.resumo.bloqueio", { motivo: t(`laboratorio.motivos.${motivo}`), n })}
                  </li>
                ))}
              </ul>
            </>
          )}
          <Alerta>{erro}</Alerta>
          <div className="flex flex-col items-start gap-1">
            <Botao
              type="button"
              variante="contorno"
              tamanho="pequeno"
              disabled={enviando}
              onClick={() =>
                void executar(async () => {
                  const atual = await exigir(cliente.GET("/api/v1/admin/laboratorio/manifesto"));
                  baixar(
                    `senpai-manifesto-laboratorio-${atual.gerado_em.slice(0, 10)}.json`,
                    `${JSON.stringify(atual, null, 2)}\n`,
                    "application/json",
                  );
                })
              }
            >
              {t("laboratorio.resumo.baixar")}
            </Botao>
            <p className="text-sm text-texto-suave">{t("laboratorio.resumo.manifesto")}</p>
          </div>
        </>
      )}
    </section>
  );
}
