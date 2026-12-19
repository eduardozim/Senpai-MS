import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { usePerfil } from "../../api/consultas";
import { useSistema } from "../../api/contexto";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { dojosDoPerfil, type DojoDoPerfil } from "../../dojos";
import { AvisoRascunho, PainelConsentimentos, useTermos } from "./consentimentos-painel";

function ConsentimentosDoDojo({ dojo }: { dojo: DojoDoPerfil }) {
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const termos = useTermos();
  const chave = ["consentimentos", dojo.id];
  const caminho = { params: { path: { dojo_id: dojo.id } } };
  const lista = useQuery({
    queryKey: chave,
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/dojos/{dojo_id}/consentimentos", { ...caminho, signal })),
  });

  if (lista.isPending) {
    return <Carregando />;
  }
  if (lista.isError) {
    return <FalhaAoCarregar erro={lista.error} tentar={() => void lista.refetch()} />;
  }
  return (
    <PainelConsentimentos
      dojoNome={dojo.nome}
      consentimentos={lista.data}
      termos={termos.data}
      publico="titular"
      conceder={async (finalidade, versao) => {
        await exigir(
          cliente.POST("/api/v1/dojos/{dojo_id}/consentimentos", {
            ...caminho,
            body: { finalidade, versao_termo: versao },
          }),
        );
        await consultas.invalidateQueries({ queryKey: chave });
      }}
      revogar={async (consentimento) => {
        await exigir(
          cliente.DELETE("/api/v1/dojos/{dojo_id}/consentimentos/{consentimento_id}", {
            params: { path: { dojo_id: dojo.id, consentimento_id: consentimento.id } },
          }),
        );
        await consultas.invalidateQueries({ queryKey: chave });
      }}
    />
  );
}

/** Consentimentos (decisão BB5): por dojo em que a pessoa é kendoca; o servidor recusa o menor. */
export function ConsentimentosConta() {
  const { t } = useTranslation();
  const { data: perfil } = usePerfil();
  const termos = useTermos();
  if (perfil === undefined) {
    return null;
  }
  const dojos = dojosDoPerfil(perfil, ["kendoca"]);
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-texto-suave">{t("conta.consentimentos.texto")}</p>
      <AvisoRascunho termos={termos.data} />
      {dojos.length === 0 ? (
        <p className="text-texto-suave">{t("conta.consentimentos.sem_dojo")}</p>
      ) : (
        dojos.map((dojo) => <ConsentimentosDoDojo key={dojo.id} dojo={dojo} />)
      )}
    </div>
  );
}
