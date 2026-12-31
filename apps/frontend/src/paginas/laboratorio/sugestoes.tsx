import { Botao } from "@senpai/ui";
import { useQuery } from "@tanstack/react-query";
import { useId } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";
import { CHAVE_LAB, relogio } from "../../laboratorio";

/** Os golpes que as regras acharam, com os motivos de dúvida e sem porcentagem (LO4). A revisão vem na próxima etapa. */
export function Sugestoes({ extracaoId, irPara }: { extracaoId: string; irPara: (ms: number) => void }) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const id = useId();
  const sugestoes = useQuery({
    queryKey: [...CHAVE_LAB, "sugestoes", extracaoId],
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/admin/laboratorio/extracoes/{extracao_id}/sugestoes", {
          params: { path: { extracao_id: extracaoId } },
          signal,
        }),
      ),
    // Quem procura os golpes já deixa a resposta aqui: não precisa pedir de novo ao mostrar.
    staleTime: 60_000,
  });
  if (sugestoes.isPending) {
    return <Carregando />;
  }
  if (sugestoes.isError) {
    return <FalhaAoCarregar erro={sugestoes.error} tentar={() => void sugestoes.refetch()} />;
  }
  const golpes = sugestoes.data;
  const duvidas = golpes.filter(({ motivos }) => motivos.length > 0).length;
  return (
    <section aria-labelledby={id} className="flex flex-col gap-2 text-sm">
      <h4 id={id} className="text-base font-bold">
        {t("laboratorio.sugestoes.titulo", { n: golpes.length })}
      </h4>
      <p className="max-w-prose text-texto-suave">
        {golpes.length === 0 ? t("laboratorio.sugestoes.nenhuma") : t("laboratorio.sugestoes.texto", { n: duvidas })}
      </p>
      {golpes.length > 0 && (
        <ul className="flex max-h-80 flex-col gap-1 overflow-y-auto pr-1">
          {golpes.map((golpe) => (
            <li key={golpe.id} className="flex flex-wrap items-center gap-2 border-b border-borda py-1">
              <Botao
                type="button"
                variante="contorno"
                tamanho="pequeno"
                onClick={() => {
                  irPara(golpe.impacto_ms);
                }}
              >
                {t("laboratorio.sugestoes.ver", { tempo: relogio(golpe.impacto_ms) })}
              </Botao>
              <span>
                {!golpe.lado
                  ? t("laboratorio.lutadores.lutador", { n: golpe.lutador })
                  : t(`laboratorio.lutadores.${golpe.lado}`)}
              </span>
              {golpe.tecnica !== null && (
                <span>
                  {t("laboratorio.sugestoes.parece", { tecnica: t(`laboratorio.tecnicas.${golpe.tecnica}`) })}
                </span>
              )}
              {golpe.motivos.length > 0 && (
                <span className="text-texto-suave">
                  {golpe.motivos.map((motivo) => t(`laboratorio.duvidas.${motivo}`)).join(" ")}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
