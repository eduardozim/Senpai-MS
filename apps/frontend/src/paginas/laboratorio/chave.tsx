import { Botao, Estado } from "@senpai/ui";
import { Copy } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { exigir } from "../../api/cliente";
import { useSistema } from "../../api/contexto";
import { Confirmar } from "../../componentes/confirmar";

/** A chave recém-criada: aparece uma vez só, aqui, e não vai para o cache das consultas (LM4). */
export function ChaveNova({ chave, aoGuardar }: { chave: string; aoGuardar: () => void }) {
  const { t } = useTranslation();
  const [copia, setCopia] = useState<"copiada" | "nao_copiou" | null>(null);
  return (
    <div className="flex flex-col gap-3 text-sm">
      <p role="status">
        <Estado tipo="atencao">{t("laboratorio.chave.uma_vez")}</Estado>
      </p>
      <div className="flex flex-col gap-3 rounded-md border border-borda p-3 sm:flex-row sm:items-center sm:justify-between">
        <code className="font-mono wrap-anywhere">{chave}</code>
        <Botao
          type="button"
          variante="contorno"
          tamanho="pequeno"
          className="shrink-0"
          onClick={() =>
            void navigator.clipboard.writeText(chave).then(
              () => {
                setCopia("copiada");
              },
              () => {
                setCopia("nao_copiou");
              },
            )
          }
        >
          <Copy aria-hidden="true" className="size-4" />
          {t("laboratorio.chave.copiar")}
        </Botao>
      </div>
      {copia !== null && <p role="status">{t(`laboratorio.chave.${copia}`)}</p>}
      <p>{t("laboratorio.chave.como")}</p>
      <div className="flex sm:justify-end">
        <Botao type="button" onClick={aoGuardar}>
          {t("laboratorio.chave.guardei")}
        </Botao>
      </div>
    </div>
  );
}

/** Trocar ou cancelar a chave: é raro, e por isso fica recolhido no fim (LN6). A chave nova aparece aqui mesmo. */
export function TrocarChave({
  nova,
  criar,
  aoGuardar,
  aoCancelar,
}: {
  nova: string | null;
  criar: () => Promise<void>;
  aoGuardar: () => void;
  aoCancelar: () => Promise<void>;
}) {
  const { t } = useTranslation();
  const { cliente } = useSistema();
  return (
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">{t("laboratorio.chave.titulo")}</summary>
      <div className="mt-3 flex flex-col gap-3">
        <p className="max-w-prose text-texto-suave">{t("laboratorio.chave.texto")}</p>
        {nova !== null && <ChaveNova chave={nova} aoGuardar={aoGuardar} />}
        <div className="flex flex-wrap gap-2">
          <Confirmar
            rotulo={t("laboratorio.chave.trocar")}
            titulo={t("laboratorio.chave.trocar_titulo")}
            texto={t("laboratorio.chave.trocar_texto")}
            acao={criar}
          />
          <Confirmar
            rotulo={t("laboratorio.chave.cancelar")}
            titulo={t("laboratorio.chave.cancelar_titulo")}
            texto={t("laboratorio.chave.cancelar_texto")}
            acao={async () => {
              await exigir(cliente.DELETE("/api/v1/admin/laboratorio/coletor/chave"));
              await aoCancelar();
            }}
          />
        </div>
      </div>
    </details>
  );
}
