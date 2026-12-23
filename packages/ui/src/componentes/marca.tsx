import { useTranslation } from "react-i18next";

import { cn, MARCA } from "../utils";

/** Bambu Shinai, fixo nos dois temas. Os detalhes do shinai usam `--marca-detalhe` (Índigo no claro, `#101827` no escuro). */
const BAMBU = "#C8A97E";
const DETALHE = "var(--marca-detalhe)";

/** Cruz de mira e nós de articulação da versão completa (`senpai-icon-transparente.svg` e `-escuro.svg`). */
function Nos() {
  return (
    <>
      <g stroke="var(--marca)" strokeWidth="5" strokeLinecap="round">
        <line x1="256" y1="42" x2="256" y2="112" />
        <line x1="256" y1="400" x2="256" y2="470" />
        <line x1="42" y1="256" x2="112" y2="256" />
        <line x1="400" y1="256" x2="470" y2="256" />
      </g>
      <g stroke={BAMBU} strokeWidth="3.5" strokeLinecap="round" fill="none">
        <polyline points="154,188 186,156 218,124" />
        <line x1="186" y1="156" x2="226" y2="196" stroke="var(--marca)" />
        <polyline points="318,298 352,332 390,294 416,256" />
        <path d="M 206 206 L 206 234 L 234 234" strokeWidth="5" />
        <path d="M 306 306 L 306 278 L 278 278" strokeWidth="5" />
      </g>
      <g fill={BAMBU}>
        <circle cx="256" cy="88" r="9" />
        <circle cx="256" cy="424" r="9" />
        <circle cx="88" cy="256" r="9" />
        <circle cx="424" cy="256" r="9" />
        <circle cx="154" cy="188" r="7" />
        <circle cx="186" cy="156" r="7" />
        <circle cx="218" cy="124" r="7" />
        <circle cx="352" cy="332" r="7" />
        <circle cx="390" cy="294" r="7" />
      </g>
      <circle cx="318" cy="298" r="7" fill="var(--marca)" />
    </>
  );
}

/**
 * Símbolo da marca (identidade visual v2.0, #175, ADR 0015): a pincelada circular e o shinai na diagonal, sem o selo
 * hanko, que espera a validação do kanji. O círculo usa `--marca` (Índigo no claro, Washi no escuro). A versão micro
 * (`senpai-icon-micro-favicon.svg`) é a padrão; a completa, com a cruz e os nós, é a do cabeçalho do site (handoff
 * v2.1).
 */
function Simbolo({ completo }: { completo: boolean }) {
  return (
    <svg
      viewBox="0 0 512 512"
      aria-hidden="true"
      className="size-8 shrink-0"
      data-marca="simbolo"
      data-versao={completo ? "completa" : "micro"}
    >
      <g fill="var(--marca)">
        <path d="M 256 76 C 156 76 76 156 76 256 C 76 356 156 436 256 436 C 320 436 376 402 408 350 C 374 390 318 412 256 412 C 170 412 102 344 102 256 C 102 168 170 100 256 100 C 295 100 330 113 358 135 C 332 100 296 76 256 76 Z" />
        <path
          d="M 248 92 C 162 96 92 168 92 256 C 92 344 162 418 250 420 C 174 410 114 342 114 256 C 114 170 174 102 248 92 Z"
          opacity="0.45"
        />
        <path
          d="M 412 168 C 428 194 436 224 436 256 C 436 292 425 326 406 354 C 420 326 426 292 424 256 C 422 224 418 195 412 168 Z"
          opacity="0.85"
        />
      </g>
      {completo && <Nos />}
      <g transform="rotate(-45 256 256)">
        <rect x="64" y="242" width="106" height="28" rx="8" fill={BAMBU} stroke={DETALHE} strokeWidth="6" />
        <g stroke={DETALHE} strokeWidth="4" strokeLinecap="round">
          <line x1="84" y1="242" x2="96" y2="270" />
          <line x1="104" y1="242" x2="116" y2="270" />
          <line x1="124" y1="242" x2="136" y2="270" />
          <line x1="144" y1="242" x2="156" y2="270" />
        </g>
        <ellipse cx="176" cy="256" rx="10" ry="34" fill={BAMBU} stroke={DETALHE} strokeWidth="6" />
        <path
          d="M 186 240 L 420 245 C 436 245 446 249 446 256 C 446 263 436 267 420 267 L 186 272 Z"
          fill={BAMBU}
          stroke={DETALHE}
          strokeWidth="6"
          strokeLinejoin="round"
        />
        <rect x="334" y="243" width="14" height="26" rx="3" fill={DETALHE} />
        <line x1="418" y1="245" x2="418" y2="267" stroke={DETALHE} strokeWidth="5" />
        <line x1="188" y1="256" x2="334" y2="256" stroke={DETALHE} strokeWidth="3.5" strokeLinecap="round" />
        <line x1="348" y1="256" x2="418" y2="256" stroke={DETALHE} strokeWidth="3.5" strokeLinecap="round" />
      </g>
    </svg>
  );
}

/**
 * Símbolo e nome do produto, em Sora: "Senp" em `--marca` (Índigo no claro, Washi no escuro) e "AI" em Bambu
 * (`secundaria`).
 */
export function Marca({
  className,
  href,
  completo = false,
}: {
  className?: string;
  href?: string;
  completo?: boolean;
}) {
  const { t } = useTranslation("comum");
  const conteudo = (
    <>
      <Simbolo completo={completo} />
      <span className="font-titulo text-lg font-bold tracking-tight text-(--marca)" data-marca="nome">
        {MARCA.slice(0, 4)}
        <span className="text-secundaria">{MARCA.slice(4)}</span>
      </span>
    </>
  );
  const classes = cn("inline-flex items-center gap-2 text-texto", className);
  if (href === undefined) {
    return <span className={classes}>{conteudo}</span>;
  }
  return (
    <a href={href} aria-label={t("marca.rotulo")} className={classes}>
      {conteudo}
    </a>
  );
}
