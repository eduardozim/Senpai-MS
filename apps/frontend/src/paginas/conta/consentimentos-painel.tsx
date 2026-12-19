import { Botao } from "@senpai/ui";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import type { components } from "../../api/esquema";
import { Alerta } from "../../componentes/campo";
import { Confirmar } from "../../componentes/confirmar";
import { useDatas } from "../../datas";
import { useEnvio } from "../../formulario";

type Consentimento = components["schemas"]["ConsentimentoSaida"];
type Termo = components["schemas"]["TermoSaida"];

export const FINALIDADES = ["servico", "treino"] as const;
export type Finalidade = (typeof FINALIDADES)[number];

export const CHAVE_TERMOS = ["termos"] as const;

/** Termos vigentes (`GET /api/v1/termos`): públicos, sem sessão. */
export function useTermos() {
  const { cliente } = useSistema();
  return useQuery({
    queryKey: CHAVE_TERMOS,
    queryFn: ({ signal }) => exigir(cliente.GET("/api/v1/termos", { signal })),
    staleTime: Infinity,
  });
}

/** Aviso fixo enquanto os termos forem rascunho, sem validação jurídica (decisão BB5). */
export function AvisoRascunho({ termos }: { termos: Termo[] | undefined }) {
  const { t } = useTranslation();
  if (termos?.some((termo) => termo.rascunho) !== true) {
    return null;
  }
  return (
    <p role="note" className="rounded-md border border-borda bg-fundo px-3 py-2 text-sm">
      {t("conta.consentimentos.rascunho")}
    </p>
  );
}

interface Props {
  dojoNome: string;
  consentimentos: Consentimento[];
  termos: Termo[] | undefined;
  publico: "titular" | "responsavel";
  conceder: (finalidade: Finalidade, versao: string) => Promise<void>;
  revogar: (consentimento: Consentimento) => Promise<void>;
}

/** Consentimentos de serviço e de treino num dojo: o termo, conceder com a versão vigente e revogar. */
export function PainelConsentimentos({ dojoNome, consentimentos, termos, publico, conceder, revogar }: Props) {
  const { t } = useTranslation();
  const datas = useDatas();
  const { erro, enviando, executar } = useEnvio();

  return (
    <section aria-label={dojoNome} className="flex flex-col gap-3 rounded-lg border border-borda bg-superficie p-4">
      <h2 className="text-lg font-bold">{dojoNome}</h2>
      <Alerta>{erro}</Alerta>
      {FINALIDADES.map((finalidade) => {
        const vigente = consentimentos.find((c) => c.finalidade === finalidade && c.revogado_em === null);
        const termo = termos?.find((item) => item.chave === finalidade && item.publico === publico);
        return (
          <div key={finalidade} className="flex flex-col gap-2 border-t border-borda pt-3">
            <h3 className="font-bold">{t(`conta.consentimentos.finalidades.${finalidade}`)}</h3>
            {vigente === undefined ? (
              <>
                <p className="text-sm text-texto-suave">{t("conta.consentimentos.sem")}</p>
                {termo !== undefined && (
                  <details className="text-sm">
                    <summary className="cursor-pointer">{termo.titulo}</summary>
                    <p className="mt-2 whitespace-pre-line text-texto-suave">{termo.texto}</p>
                  </details>
                )}
                <div>
                  <Botao
                    type="button"
                    tamanho="pequeno"
                    disabled={enviando || termo === undefined}
                    onClick={() => void executar(() => conceder(finalidade, termo?.versao ?? ""))}
                  >
                    {t("conta.consentimentos.conceder")}
                  </Botao>
                </div>
              </>
            ) : (
              <>
                <p className="text-sm text-texto-suave">
                  {t(
                    vigente.pelo_responsavel
                      ? "conta.consentimentos.vigente_responsavel"
                      : "conta.consentimentos.vigente",
                    {
                      data: datas.instante(vigente.concedido_em),
                      versao: vigente.versao_termo,
                    },
                  )}
                </p>
                <div>
                  <Confirmar
                    rotulo={t("conta.consentimentos.revogar")}
                    titulo={t("conta.consentimentos.revogar_titulo")}
                    texto={t(
                      publico === "responsavel" && finalidade === "servico"
                        ? "conta.consentimentos.revogar_servico_menor"
                        : "conta.consentimentos.revogar_texto",
                    )}
                    acao={() => revogar(vigente)}
                  />
                </div>
              </>
            )}
          </div>
        );
      })}
      {consentimentos.some((c) => c.revogado_em !== null) && (
        <details className="border-t border-borda pt-3 text-sm">
          <summary className="cursor-pointer">{t("conta.consentimentos.historico")}</summary>
          <ul className="mt-2 flex flex-col gap-1 text-texto-suave">
            {consentimentos
              .filter((c) => c.revogado_em !== null)
              .map((c) => (
                <li key={c.id}>
                  {t("conta.consentimentos.revogado", {
                    finalidade: t(`conta.consentimentos.finalidades.${c.finalidade}`),
                    inicio: datas.instante(c.concedido_em),
                    fim: datas.instante(c.revogado_em),
                  })}
                </li>
              ))}
          </ul>
        </details>
      )}
    </section>
  );
}
