import { useId, useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../api/cliente";
import { useSistema } from "../api/contexto";
import type { components } from "../api/esquema";
import { Confirmar } from "./confirmar";

/** Motivos da suspensão: a lista fechada da API, sem texto livre (V2). */
const MOTIVOS_SUSPENSAO = ["seguranca", "uso_indevido", "pedido_do_titular"] as const;
type Motivo = (typeof MOTIVOS_SUSPENSAO)[number];

/**
 * Suspender e reativar a conta (F07-07d, decisões FF8 e GG5), só para o administrador da plataforma. A suspensão vale
 * para a plataforma toda e encerra as sessões; a API recusa a própria conta e a de outro administrador. Na conta ativa,
 * também o reinício do MFA (MFA-2, #164; D2), com as mesmas recusas. Usado em "Membros" e em "Contas" (#281; CV6).
 */
export function AcoesDaConta({
  nome,
  usuarioId,
  situacao,
  mfaAtivo = true,
  recarregar,
}: {
  nome: string;
  usuarioId: string;
  situacao: components["schemas"]["ContaPlataformaSaida"]["situacao"];
  /** Sem a verificação ativa, não há o que reiniciar. "Membros" não sabe e deixa o servidor responder. */
  mfaAtivo?: boolean;
  recarregar: () => Promise<void>;
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  const id = useId();
  const [motivo, setMotivo] = useState<Motivo>("seguranca");
  const [mfaReiniciado, setMfaReiniciado] = useState(false);
  const caminho = { params: { path: { usuario_id: usuarioId } } };
  if (situacao === "suspensa") {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <Confirmar
          rotulo={t("dojo.membros.reativar")}
          titulo={t("dojo.membros.reativar_titulo", { nome })}
          texto={t("dojo.membros.reativar_texto")}
          acao={async () => {
            await exigir(cliente.POST("/api/v1/admin/usuarios/{usuario_id}/reativar", caminho));
            await recarregar();
          }}
        />
      </div>
    );
  }
  if (situacao !== "ativa") {
    return null;
  }
  return (
    <div className="flex flex-wrap items-center gap-2">
      <label htmlFor={id} className="sr-only">
        {t("dojo.membros.motivo", { nome })}
      </label>
      <select
        id={id}
        value={motivo}
        onChange={(evento) => {
          setMotivo(evento.target.value as Motivo);
        }}
        className="h-9 rounded-md border border-borda bg-superficie px-2 text-sm text-texto"
      >
        {MOTIVOS_SUSPENSAO.map((opcao) => (
          <option key={opcao} value={opcao}>
            {t(`dojo.membros.motivos.${opcao}`)}
          </option>
        ))}
      </select>
      <Confirmar
        rotulo={t("dojo.membros.suspender")}
        titulo={t("dojo.membros.suspender_titulo", { nome, motivo: t(`dojo.membros.motivos.${motivo}`) })}
        texto={t("dojo.membros.suspender_texto")}
        acao={async () => {
          await exigir(cliente.POST("/api/v1/admin/usuarios/{usuario_id}/suspender", { ...caminho, body: { motivo } }));
          await recarregar();
        }}
      />
      {mfaAtivo && (
        <Confirmar
          rotulo={t("dojo.membros.reiniciar_mfa")}
          titulo={t("dojo.membros.reiniciar_mfa_titulo", { nome })}
          texto={t("dojo.membros.reiniciar_mfa_texto")}
          acao={async () => {
            await exigir(cliente.POST("/api/v1/admin/usuarios/{usuario_id}/mfa/reiniciar", caminho));
            setMfaReiniciado(true);
            await recarregar();
          }}
        />
      )}
      {mfaReiniciado && (
        <p role="status" className="w-full text-sm">
          {t("dojo.membros.mfa_reiniciado", { nome })}
        </p>
      )}
    </div>
  );
}
