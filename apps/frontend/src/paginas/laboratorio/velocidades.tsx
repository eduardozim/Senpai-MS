import { Botao } from "@senpai/ui";
import { useTranslation } from "react-i18next";

/**
 * Ao lado da decisão (LV3, #330), a altura do vídeo é o que sobra da janela: fora os 21 rem do cabeçalho, do progresso,
 * da linha do tempo e dos botões. A largura segue a proporção, para as marcações continuarem em cima do vídeo.
 */
export const LARGURA_AO_LADO = "@3xl:mx-auto @3xl:w-[min(100%,calc(var(--proporcao)*max(12rem,100dvh-21rem)))]";

/** Velocidades do vídeo (LS3), da normal à mais lenta. */
export const VELOCIDADES = [1, 0.5, 0.25] as const;
export type Velocidade = (typeof VELOCIDADES)[number];

export function Velocidades({
  velocidade,
  aoMudar,
}: {
  velocidade: Velocidade;
  aoMudar: (velocidade: Velocidade) => void;
}) {
  const { t } = useTranslation();
  return (
    <div role="group" aria-label={t("laboratorio.curadoria.velocidade")} className="flex flex-wrap gap-2 sm:ml-auto">
      {VELOCIDADES.map((opcao) => (
        <Botao
          key={opcao}
          type="button"
          variante={opcao === velocidade ? "primaria" : "contorno"}
          tamanho="pequeno"
          aria-pressed={opcao === velocidade}
          onClick={() => {
            aoMudar(opcao);
          }}
        >
          {t(`laboratorio.curadoria.velocidades.${opcao === 1 ? "normal" : opcao === 0.5 ? "meia" : "quarto"}`)}
        </Botao>
      ))}
    </div>
  );
}
