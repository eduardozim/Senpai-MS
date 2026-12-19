import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { FormExclusao } from "./exclusao-form";
import { Exportacoes } from "./exportacoes";

/** Dados e exclusão da conta (decisão BB7). Agendada a exclusão, a sessão termina e a tela sai do sistema. */
export function DadosConta() {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const consultas = useQueryClient();
  const navegar = useNavigate();
  return (
    <div className="flex flex-col gap-10">
      <Exportacoes
        chave={["exportacoes"]}
        listar={(signal) => exigir(cliente.GET("/api/v1/me/exportacoes", { signal }))}
        pedir={(incluir_midia) => exigir(cliente.POST("/api/v1/me/exportacao", { body: { incluir_midia } }))}
        gerarUrl={(id) =>
          exigir(cliente.GET("/api/v1/me/exportacoes/{exportacao_id}/url", { params: { path: { exportacao_id: id } } }))
        }
      />
      <FormExclusao
        texto={t("conta.exclusao.texto")}
        agendar={(senha, codigo) => exigir(cliente.POST("/api/v1/me/exclusao", { body: { senha, codigo } }))}
        agendada={(resposta) => {
          consultas.clear();
          void navegar("/exclusao-agendada", { replace: true, state: { executar_em: resposta.executar_em } });
        }}
      />
    </div>
  );
}
