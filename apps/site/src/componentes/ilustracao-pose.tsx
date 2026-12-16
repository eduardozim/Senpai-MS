import { useTranslation } from "react-i18next";

/**
 * Ilustração original: o esqueleto de pose (pontos e ligações, como a saída do modelo) de um kendoka em kamae, de
 * perfil, com o shinai à frente. Desenho esquemático, sem foto e sem dados de pessoa real.
 */
const PONTOS = {
  cabeca: [118, 38],
  ombro: [112, 74],
  cotovelo: [140, 102],
  punho: [160, 112],
  quadril: [104, 144],
  joelhoF: [130, 186],
  tornozeloF: [138, 230],
  joelhoT: [92, 188],
  tornozeloT: [72, 230],
} as const;

const LIGACOES: readonly (readonly [keyof typeof PONTOS, keyof typeof PONTOS])[] = [
  ["cabeca", "ombro"],
  ["ombro", "cotovelo"],
  ["cotovelo", "punho"],
  ["ombro", "quadril"],
  ["quadril", "joelhoF"],
  ["joelhoF", "tornozeloF"],
  ["quadril", "joelhoT"],
  ["joelhoT", "tornozeloT"],
];

export function IlustracaoPose({ className }: { className?: string }) {
  const { t } = useTranslation();
  const [px, py] = PONTOS.punho;
  return (
    <svg viewBox="0 0 240 250" role="img" aria-label={t("inicio.hero.ilustracao")} className={className}>
      <line x1={px} y1={py} x2={226} y2={48} stroke="var(--texto-suave)" strokeWidth="4" strokeLinecap="round" />
      {LIGACOES.map(([de, para]) => (
        <line
          key={`${de}-${para}`}
          x1={PONTOS[de][0]}
          y1={PONTOS[de][1]}
          x2={PONTOS[para][0]}
          y2={PONTOS[para][1]}
          stroke="var(--secundaria)"
          strokeWidth="5"
          strokeLinecap="round"
        />
      ))}
      {Object.entries(PONTOS).map(([nome, [x, y]]) => (
        <circle key={nome} cx={x} cy={y} r={nome === "cabeca" ? 14 : 6} fill="var(--destaque)" />
      ))}
    </svg>
  );
}
