import { useQuery } from "@tanstack/react-query";
import { useId } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Carregando, FalhaAoCarregar } from "../../componentes/estados";

/**
 * Escolha do aluno entre os compartilhamentos vigentes recebidos (decisão BB11): metas e pareceres de outra pessoa
 * só existem para quem ela compartilhou.
 */
export function EscolherAluno({
  dojoId,
  valor,
  mudar,
}: {
  dojoId: string;
  valor: string;
  mudar: (id: string) => void;
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const id = useId();
  const recebidos = useQuery({
    queryKey: ["compartilhamentos-recebidos", dojoId],
    queryFn: ({ signal }) =>
      exigir(
        cliente.GET("/api/v1/dojos/{dojo_id}/compartilhamentos/recebidos", {
          params: { path: { dojo_id: dojoId } },
          signal,
        }),
      ),
  });
  if (recebidos.isPending) {
    return <Carregando />;
  }
  if (recebidos.isError) {
    return <FalhaAoCarregar erro={recebidos.error} tentar={() => void recebidos.refetch()} />;
  }
  if (recebidos.data.length === 0) {
    return <p className="text-sm text-texto-suave">{t("ensino.sem_alunos")}</p>;
  }
  return (
    <div className="flex max-w-md flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {t("ensino.aluno")}
      </label>
      <select
        id={id}
        value={valor}
        onChange={(evento) => {
          mudar(evento.target.value);
        }}
        className="h-10 rounded-md border border-borda bg-superficie px-3 text-texto"
      >
        <option value="">{t("ensino.escolher_aluno")}</option>
        {recebidos.data.map((item) => (
          <option key={item.id} value={item.pessoa.id}>
            {item.pessoa.nome}
          </option>
        ))}
      </select>
    </div>
  );
}
