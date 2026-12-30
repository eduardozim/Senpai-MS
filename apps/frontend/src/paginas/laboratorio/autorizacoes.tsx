import { Estado } from "@senpai/ui";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Confirmar } from "../../componentes/confirmar";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { useDatas } from "../../datas";
import { CHAVE_LAB, confirmacaoValida, type Fonte } from "../../laboratorio";
import { useCanais, useFontes, useLicencas } from "./consultas";

function Autorizacao({ fonte }: { fonte: Fonte }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const datas = useDatas();
  const licencas = useLicencas(fonte.id);
  const valida = confirmacaoValida(licencas.data ?? []);
  return (
    <li className="flex flex-col gap-2 rounded-md border border-borda p-3 text-sm">
      <p className="font-medium wrap-anywhere">{fonte.nome}</p>
      {licencas.isPending ? (
        <Carregando />
      ) : licencas.isError ? (
        <FalhaAoCarregar erro={licencas.error} tentar={() => void licencas.refetch()} />
      ) : (
        <p>
          <Estado tipo={valida === undefined ? "atencao" : "sucesso"}>
            {valida === undefined
              ? t("laboratorio.autorizacoes.sem")
              : t("laboratorio.autorizacoes.confirmada", { data: datas.instante(valida.criada_em) })}
          </Estado>
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {valida !== undefined && (
          <Confirmar
            rotulo={t("laboratorio.autorizacoes.retirar")}
            titulo={t("laboratorio.autorizacoes.retirar_titulo", { nome: fonte.nome })}
            texto={t("laboratorio.autorizacoes.retirar_texto")}
            acao={async () => {
              await exigir(
                cliente.POST("/api/v1/admin/laboratorio/licencas/{licenca_id}/retirar", {
                  params: { path: { licenca_id: valida.id } },
                }),
              );
              await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
            }}
          />
        )}
        <Confirmar
          rotulo={t("laboratorio.apagar.botao")}
          titulo={t("laboratorio.apagar.titulo", { nome: fonte.nome })}
          texto={t("laboratorio.apagar.texto")}
          acao={async () => {
            await exigir(
              cliente.DELETE("/api/v1/admin/laboratorio/fontes/{fonte_id}", {
                params: { path: { fonte_id: fonte.id } },
              }),
            );
            await consultas.invalidateQueries({ queryKey: CHAVE_LAB });
          }}
        />
      </div>
    </li>
  );
}

/** As pastas já confirmadas, recolhidas, com a retirada da confirmação. As dos canais ficam na internet (LM7). */
export function Autorizacoes() {
  const { t } = useTranslation();
  const fontes = useFontes();
  const canais = useCanais();
  const doCanal = new Set(canais.data?.map((canal) => canal.fonte_id));
  const pastas = fontes.data?.filter((fonte) => !doCanal.has(fonte.id));
  if (fontes.isPending || canais.isPending) {
    return <Carregando />;
  }
  if (fontes.isError) {
    return <FalhaAoCarregar erro={fontes.error} tentar={() => void fontes.refetch()} />;
  }
  if (pastas === undefined || pastas.length === 0) {
    return null;
  }
  return (
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">
        {t("laboratorio.autorizacoes.titulo", { n: pastas.length })}
      </summary>
      <ul className="mt-3 flex flex-col gap-2">
        {pastas.map((fonte) => (
          <Autorizacao key={fonte.id} fonte={fonte} />
        ))}
      </ul>
    </details>
  );
}
