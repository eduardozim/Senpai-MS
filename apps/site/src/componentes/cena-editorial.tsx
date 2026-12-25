import { cn, OVERLAY } from "@senpai/ui";
import { useTranslation } from "react-i18next";

export type ImagemEditorial = "hero" | "shiai" | "keiko" | "sensei";

const ATIVOS: Record<ImagemEditorial, { src: string; largura: number; altura: number; proporcao: string }> = {
  hero: { src: "/imagens/dojo-hero.jpg", largura: 864, altura: 1152, proporcao: "aspect-[3/4]" },
  shiai: { src: "/imagens/shiai-duelo.jpg", largura: 1344, altura: 756, proporcao: "aspect-video" },
  keiko: { src: "/imagens/keiko-suburi.jpg", largura: 1344, altura: 756, proporcao: "aspect-video" },
  sensei: { src: "/imagens/dojo-sensei.jpg", largura: 1344, altura: 756, proporcao: "aspect-video" },
};

/** Esqueleto estilizado para a foto editorial da abertura (ilustração de divulgação no estilo do overlay v2.0). */
const PONTOS_HERO: Record<string, readonly [number, number]> = {
  cabeca: [315, 250],
  ombro: [315, 360],
  cotovelo: [390, 465],
  punho: [455, 515],
  quadril: [320, 560],
  joelhoF: [345, 760],
  tornozeloF: [345, 965],
  joelhoT: [255, 755],
  tornozeloT: [200, 940],
};

const LIGACOES: readonly (readonly [string, string])[] = [
  ["cabeca", "ombro"],
  ["ombro", "cotovelo"],
  ["cotovelo", "punho"],
  ["ombro", "quadril"],
  ["quadril", "joelhoF"],
  ["joelhoF", "tornozeloF"],
  ["quadril", "joelhoT"],
  ["joelhoT", "tornozeloT"],
];

/** Esqueleto estilizado para a foto editorial de shiai (kendoka à esquerda executando men). */
const PONTOS_SHIAI: Record<string, readonly [number, number]> = {
  cabeca: [460, 195],
  ombro: [445, 270],
  cotovelo: [560, 270],
  punho: [655, 260],
  quadril: [430, 420],
  joelhoF: [500, 530],
  tornozeloF: [535, 650],
  joelhoT: [340, 520],
  tornozeloT: [240, 625],
};

const PERNAS = new Set(["quadril-joelhoF", "joelhoF-tornozeloF", "quadril-joelhoT", "joelhoT-tornozeloT"]);
const TRACEJADO_GRANDE = OVERLAY.tracejado.map((medida) => medida * 2).join(" ");

function SobreposicaoEsqueleto({ variante, baixaConfianca }: { variante: "hero" | "shiai"; baixaConfianca: boolean }) {
  const pontos = variante === "hero" ? PONTOS_HERO : PONTOS_SHIAI;
  const viewBox = variante === "hero" ? "0 0 864 1152" : "0 0 1344 756";
  const escala = variante === "hero" ? 2.4 : 2.6;

  return (
    <svg
      viewBox={viewBox}
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 size-full"
      preserveAspectRatio="xMidYMid slice"
    >
      {(
        [
          [OVERLAY.contorno, OVERLAY.espessuraContorno * escala, 4],
          [OVERLAY.linha, OVERLAY.espessuraLinha * escala, 0],
        ] as const
      ).map(([cor, espessura, borda]) => (
        <g key={cor}>
          {LIGACOES.map(([de, para]) => {
            const pDe = pontos[de];
            const pPara = pontos[para];
            const tracejar = baixaConfianca && PERNAS.has(`${de}-${para}`);
            return (
              <line
                key={`${de}-${para}`}
                x1={pDe[0]}
                y1={pDe[1]}
                x2={pPara[0]}
                y2={pPara[1]}
                stroke={cor}
                strokeWidth={espessura}
                strokeLinecap={tracejar ? "butt" : "round"}
                strokeDasharray={tracejar ? TRACEJADO_GRANDE : undefined}
              />
            );
          })}
          {Object.entries(pontos).map(([nome, [x, y]]) => (
            <circle key={nome} cx={x} cy={y} r={6.5 + borda} fill={cor} />
          ))}
        </g>
      ))}
    </svg>
  );
}

/**
 * Moldura editorial com foto local otimizada (`apps/site/public/imagens/`), retículas inspiradas no Manual v2.0 e
 * overlay de pose opcional. Usa `fetchPriority="high"` somente na imagem LCP (abertura) e `loading="lazy"` nas demais.
 */
export function CenaEditorial({
  imagem,
  rotulo,
  prioridade = false,
  overlay = false,
  baixaConfianca = false,
  className,
}: {
  imagem: ImagemEditorial;
  rotulo: string;
  prioridade?: boolean;
  overlay?: boolean;
  baixaConfianca?: boolean;
  className?: string;
}) {
  const { t } = useTranslation();
  const ativo = ATIVOS[imagem];
  const podeOverlay = overlay && (imagem === "hero" || imagem === "shiai");

  return (
    <div
      className={cn(
        "relative overflow-hidden rounded-lg border border-borda bg-video shadow-md",
        ativo.proporcao,
        className,
      )}
    >
      <img
        src={ativo.src}
        alt={t(rotulo)}
        width={ativo.largura}
        height={ativo.altura}
        fetchPriority={prioridade ? "high" : undefined}
        loading={prioridade ? undefined : "lazy"}
        decoding="async"
        className="size-full object-cover"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-gradient-to-t from-video/45 via-transparent to-video/10"
      />
      {podeOverlay && <SobreposicaoEsqueleto variante={imagem} baixaConfianca={baixaConfianca} />}
      {/* Cantos sutis de enquadramento técnico inspirados nas pranchas do Manual v2.0 */}
      <span
        aria-hidden="true"
        className="pointer-events-none absolute top-3 left-3 size-4 border-t-2 border-l-2 border-madeira/70"
      />
      <span
        aria-hidden="true"
        className="pointer-events-none absolute right-3 bottom-3 size-4 border-r-2 border-b-2 border-madeira/70"
      />
    </div>
  );
}
