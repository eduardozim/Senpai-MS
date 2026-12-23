import { useTranslation } from "react-i18next";

import { cn, MARCA } from "../utils";

/** Cores fixas do shinai, do manual: Bambu Shinai com os detalhes em Índigo. */
const BAMBU = "#C8A97E";
const INDIGO = "#1B2A4A";

/**
 * Símbolo da marca na versão micro (identidade visual v2.0, #175, ADR 0015): a pincelada circular e o shinai na
 * diagonal, sem o selo hanko, que espera a validação do kanji. O círculo usa `--marca` (Índigo no claro, Washi no
 * escuro). Desenho do arquivo `senpai-icon-micro-favicon.svg` entregue pelo responsável.
 */
function Simbolo() {
  return (
    <svg viewBox="0 0 512 512" aria-hidden="true" className="size-8 shrink-0" data-marca="simbolo">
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
      <g transform="rotate(-45 256 256)">
        <rect x="64" y="242" width="106" height="28" rx="8" fill={BAMBU} stroke={INDIGO} strokeWidth="6" />
        <g stroke={INDIGO} strokeWidth="4" strokeLinecap="round">
          <line x1="84" y1="242" x2="96" y2="270" />
          <line x1="104" y1="242" x2="116" y2="270" />
          <line x1="124" y1="242" x2="136" y2="270" />
          <line x1="144" y1="242" x2="156" y2="270" />
        </g>
        <ellipse cx="176" cy="256" rx="10" ry="34" fill={BAMBU} stroke={INDIGO} strokeWidth="6" />
        <path
          d="M 186 240 L 420 245 C 436 245 446 249 446 256 C 446 263 436 267 420 267 L 186 272 Z"
          fill={BAMBU}
          stroke={INDIGO}
          strokeWidth="6"
          strokeLinejoin="round"
        />
        <rect x="334" y="243" width="14" height="26" rx="3" fill={INDIGO} />
        <line x1="418" y1="245" x2="418" y2="267" stroke={INDIGO} strokeWidth="5" />
        <line x1="188" y1="256" x2="334" y2="256" stroke={INDIGO} strokeWidth="3.5" strokeLinecap="round" />
        <line x1="348" y1="256" x2="418" y2="256" stroke={INDIGO} strokeWidth="3.5" strokeLinecap="round" />
      </g>
    </svg>
  );
}

/** Símbolo e nome do produto, com o "AI" em Bambu (`secundaria`), em Sora. */
export function Marca({ className, href }: { className?: string; href?: string }) {
  const { t } = useTranslation("comum");
  const conteudo = (
    <>
      <Simbolo />
      <span className="font-titulo text-lg font-bold tracking-tight" data-marca="nome">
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
