import { Estado } from "@senpai/ui";
import { useTranslation } from "react-i18next";

import type { Analise, Tipo } from "../../analise/envio";
import { lerDocumento } from "../../analise/documento";
import type { Processado } from "../../analise/processar";
import { AvisoInterrupcoes } from "./interrupcoes";

export const VEREDITOS = ["VALIDO", "INVALIDO", "INCONCLUSIVO", "INDETERMINADO"] as const;

/** Ressalvas conhecidas dos esquemas `match-analysis.v1` e `training-analysis.v1`. */
export const RESSALVAS = [
  "leitura_incompleta",
  "fps_variavel",
  "limites_nao_detectados",
  "limites_parciais",
  "sem_imagem",
  "modalidade_nao_informada",
] as const;

const lista = (valor: unknown): unknown[] => (Array.isArray(valor) ? valor : []);

function contagem(documento: Record<string, unknown>): Partial<Record<(typeof VEREDITOS)[number], number>> | null {
  const valor = documento.counts;
  if (typeof valor !== "object" || valor === null) {
    return null;
  }
  const saida: Partial<Record<(typeof VEREDITOS)[number], number>> = {};
  for (const veredito of VEREDITOS) {
    const n = (valor as Record<string, unknown>)[veredito];
    if (typeof n === "number") {
      saida[veredito] = n;
    }
  }
  return saida;
}

/**
 * Resumo da análise concluída (F07-05b, #147; decisão DD11): só o que o documento traz. Na luta, golpes por veredito
 * (não é placar: V10 sem decisão); no treino, quantos praticantes foram encontrados. As ressalvas vêm traduzidas; uma
 * desconhecida aparece pelo código. O resultado completo (vídeo, linha do tempo e golpes) abre pelo botão "Ver o resultado" (F07-06b).
 */
export function ResumoAnalise({ analise, tipo, resultado }: { analise: Analise; tipo: Tipo; resultado: Processado }) {
  const { t } = useTranslation();
  const documento = analise.documento;
  const lido = lerDocumento(documento);
  const ressalvas = lista(documento.flags).filter((flag): flag is string => typeof flag === "string");
  const vereditos = tipo === "luta" ? contagem(documento) : null;
  const praticantes = tipo === "treino" ? lista(documento.kenshis).length : null;

  return (
    <div className="flex flex-col gap-3 rounded-lg border border-borda border-l-4 border-l-sucesso bg-superficie p-5 shadow-xs">
      {/* O aviso de fim vai para o leitor de tela; o título continua título. */}
      <div role="status" className="flex items-center gap-2">
        <h2 className="text-lg font-bold">
          <Estado tipo="sucesso">{t("analise.resumo.titulo")}</Estado>
        </h2>
      </div>
      <p className="text-sm">
        {t("analise.quadros", { quadros: resultado.quadros.length, comPessoa: resultado.comPessoa })}
      </p>
      {vereditos !== null && (
        <div className="flex flex-col gap-1">
          <h3 className="font-medium">{t("analise.resumo.golpes")}</h3>
          <ul className="text-sm">
            {VEREDITOS.map((veredito) => (
              <li key={veredito}>{t(`analise.resumo.vereditos.${veredito}`, { n: vereditos[veredito] ?? 0 })}</li>
            ))}
          </ul>
          <p className="text-sm text-texto-suave">{t("analise.resumo.nao_placar")}</p>
        </div>
      )}
      {lido?.schema_version === "match-analysis.v1" && <AvisoInterrupcoes interrupcoes={lido.interruptions} />}
      {praticantes !== null && <p className="text-sm">{t("analise.resumo.praticantes", { n: praticantes })}</p>}
      {ressalvas.length > 0 && (
        <div className="flex flex-col gap-1">
          <h3 className="font-medium">{t("analise.resumo.ressalvas")}</h3>
          <ul className="list-disc pl-5 text-sm">
            {ressalvas.map((flag) => (
              <li key={flag}>{t(`analise.resumo.flags.${flag}`, { defaultValue: flag })}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
