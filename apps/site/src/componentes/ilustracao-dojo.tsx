import { OVERLAY } from "@senpai/ui";
import { useId } from "react";
import { useTranslation } from "react-i18next";

/**
 * Ilustração editorial (handoff v2.1, item 05; ADR 0015, decisão 9): um dojo tradicional, com shoji e piso de
 * madeira, e um kendoka em chudan-no-kamae, com o esqueleto de pose no estilo do overlay do player. Desenho vetorial
 * original, feito para demonstração: não é foto, não mostra pessoa real e não sai de uma análise.
 */

/** Pontos do esqueleto (perfil, virado para a esquerda). */
const PONTOS = {
  cabeca: [206, 270],
  ombro: [206, 312],
  cotovelo: [176, 344],
  punho: [152, 360],
  quadril: [214, 402],
  joelhoF: [190, 490],
  tornozeloF: [170, 582],
  joelhoT: [242, 492],
  tornozeloT: [262, 584],
} as const;

type Ponto = keyof typeof PONTOS;

const LIGACOES: readonly (readonly [Ponto, Ponto])[] = [
  ["cabeca", "ombro"],
  ["ombro", "cotovelo"],
  ["cotovelo", "punho"],
  ["ombro", "quadril"],
  ["quadril", "joelhoF"],
  ["joelhoF", "tornozeloF"],
  ["quadril", "joelhoT"],
  ["joelhoT", "tornozeloT"],
];

/** Ligações das pernas, que o hakama encobre: na variante de baixa confiança, saem tracejadas. */
const PERNAS = new Set(["quadril-joelhoF", "joelhoF-tornozeloF", "quadril-joelhoT", "joelhoT-tornozeloT"]);

/** Traço da baixa confiança (`OVERLAY.tracejado`, o mesmo do player), dobrado como a espessura da ilustração. */
const TRACEJADO = OVERLAY.tracejado.map((medida) => medida * 2).join(" ");

/** Tábuas do piso: linhas que convergem para o ponto de fuga, cortadas no rodapé da parede (y = 400). */
const FUGA = { x: 180, y: 330 };
const TABUAS = Array.from({ length: 19 }, (_, i) => -360 + i * 60).map((x) => ({
  x1: FUGA.x + (x - FUGA.x) * ((400 - FUGA.y) / (640 - FUGA.y)),
  x2: x,
}));

/** Ripas do shoji: verticais a cada 24 px e horizontais a cada 40 px. */
function Shoji({ x, largura }: { x: number; largura: number }) {
  const verticais = Array.from({ length: Math.floor(largura / 24) - 1 }, (_, i) => x + (i + 1) * 24);
  const horizontais = [100, 140, 180, 220, 260];
  return (
    <g>
      <rect x={x} y={60} width={largura} height={240} fill="#F8F4EA" stroke="#6E4C34" strokeWidth="4" />
      <g stroke="#7A5A3C" strokeWidth="2">
        {verticais.map((vx) => (
          <line key={vx} x1={vx} y1={60} x2={vx} y2={300} />
        ))}
        {horizontais.map((hy) => (
          <line key={hy} x1={x} y1={hy} x2={x + largura} y2={hy} />
        ))}
      </g>
    </g>
  );
}

/**
 * `baixaConfianca` desenha as pernas tracejadas, como o player faz com os trechos de baixa confiança (#187). Aqui é
 * só ilustração.
 */
export function IlustracaoDojo({
  className,
  rotulo = "inicio.hero.ilustracao",
  baixaConfianca = false,
}: {
  className?: string;
  rotulo?: string;
  baixaConfianca?: boolean;
}) {
  const { t } = useTranslation();
  const id = useId();
  const piso = `${id}-piso`;
  const luz = `${id}-luz`;
  return (
    <svg
      viewBox="0 0 360 640"
      role="img"
      aria-label={t(rotulo)}
      className={className}
      preserveAspectRatio="xMidYMid slice"
    >
      <defs>
        <linearGradient id={piso} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#B9844F" />
          <stop offset="1" stopColor="#7E5130" />
        </linearGradient>
        <radialGradient id={luz} cx="0.5" cy="0.2" r="0.6">
          <stop offset="0" stopColor="#FFF7E6" stopOpacity="0.45" />
          <stop offset="1" stopColor="#FFF7E6" stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* Parede, viga, pilares e shoji */}
      <rect width="360" height="400" fill="#EDE3CF" />
      <Shoji x={24} largura={144} />
      <Shoji x={192} largura={144} />
      <rect width="360" height="40" fill="#5A3B26" />
      <rect x="0" width="16" height="400" fill="#6E4C34" />
      <rect x="172" width="16" height="400" fill="#6E4C34" />
      <rect x="344" width="16" height="400" fill="#6E4C34" />
      <rect y="300" width="360" height="100" fill="#8A5E3C" />
      <g stroke="#6E4C34" strokeWidth="2">
        {[40, 80, 120, 160, 200, 240, 280, 320].map((x) => (
          <line key={x} x1={x} y1={300} x2={x} y2={400} />
        ))}
      </g>

      {/* Piso de madeira em perspectiva, com o reflexo da luz das janelas */}
      <rect y="400" width="360" height="240" fill={`url(#${piso})`} />
      <g stroke="#6A4326" strokeWidth="1.5" opacity="0.6">
        {TABUAS.map(({ x1, x2 }) => (
          <line key={x2} x1={x1} y1={400} x2={x2} y2={640} />
        ))}
      </g>
      <rect y="400" width="360" height="240" fill={`url(#${luz})`} />
      <ellipse cx="216" cy="596" rx="78" ry="10" fill="#3B2414" opacity="0.35" />

      {/* Kendoka em chudan-no-kamae, de perfil */}
      <g>
        <path d="M 186 398 L 246 398 L 280 590 L 156 590 Z" fill="#1B2238" />
        <g stroke="#2C3554" strokeWidth="2">
          <line x1="200" y1="410" x2="182" y2="586" />
          <line x1="216" y1="410" x2="214" y2="586" />
          <line x1="232" y1="410" x2="250" y2="586" />
        </g>
        <ellipse cx="166" cy="592" rx="14" ry="5" fill="#D9B48F" />
        <ellipse cx="268" cy="594" rx="14" ry="5" fill="#D9B48F" />
        <path d="M 184 300 C 196 292 226 292 240 300 L 246 398 L 186 398 Z" fill="#22305A" />
        <rect x="186" y="322" width="58" height="70" rx="18" fill="#2B1E1A" />
        <path d="M 192 330 C 206 324 226 324 238 330" stroke="#5A4034" strokeWidth="3" fill="none" />
        <path d="M 184 392 L 248 392 L 252 430 L 180 430 Z" fill="#141A2B" />
        <g stroke="#2C3554" strokeWidth="2">
          <line x1="198" y1="394" x2="196" y2="428" />
          <line x1="216" y1="394" x2="216" y2="428" />
          <line x1="234" y1="394" x2="236" y2="428" />
        </g>
        <path d="M 182 286 C 176 300 180 318 196 322 L 236 322 C 246 312 244 296 236 288 Z" fill="#1A1F2E" />
        <circle cx="210" cy="268" r="26" fill="#1A1F2E" />
        <rect x="184" y="252" width="18" height="34" rx="6" fill="#2A3042" />
        <g stroke="#B8B8B8" strokeWidth="1.5">
          <line x1="185" y1="258" x2="201" y2="258" />
          <line x1="185" y1="264" x2="201" y2="264" />
          <line x1="185" y1="270" x2="201" y2="270" />
          <line x1="185" y1="276" x2="201" y2="276" />
          <line x1="185" y1="282" x2="201" y2="282" />
          <line x1="193" y1="254" x2="193" y2="286" />
        </g>
        <path d="M 196 312 L 172 344 L 150 358" stroke="#22305A" strokeWidth="16" strokeLinecap="round" fill="none" />
        <line x1="22" y1="292" x2="140" y2="356" stroke="#D8BE8E" strokeWidth="7" strokeLinecap="round" />
        <line x1="22" y1="292" x2="34" y2="298" stroke="#EFE6D6" strokeWidth="8" strokeLinecap="round" />
        <line x1="136" y1="354" x2="172" y2="370" stroke="#EFE6D6" strokeWidth="8" strokeLinecap="round" />
        <ellipse cx="138" cy="355" rx="4" ry="11" fill="#2B1E1A" transform="rotate(28 138 355)" />
        <circle cx="152" cy="360" r="10" fill="#3A2A22" />
        <circle cx="168" cy="368" r="10" fill="#3A2A22" />
      </g>

      {/* Esqueleto de pose no estilo do overlay do player */}
      {(
        [
          [OVERLAY.contorno, OVERLAY.espessuraContorno * 2, 3],
          [OVERLAY.linha, OVERLAY.espessuraLinha * 2, 0],
        ] as const
      ).map(([cor, espessura, borda]) => (
        <g key={cor}>
          {LIGACOES.map(([de, para]) => (
            <line
              key={`${de}-${para}`}
              x1={PONTOS[de][0]}
              y1={PONTOS[de][1]}
              x2={PONTOS[para][0]}
              y2={PONTOS[para][1]}
              stroke={cor}
              strokeWidth={espessura}
              strokeLinecap={baixaConfianca && PERNAS.has(`${de}-${para}`) ? "butt" : "round"}
              strokeDasharray={baixaConfianca && PERNAS.has(`${de}-${para}`) ? TRACEJADO : undefined}
            />
          ))}
          {Object.entries(PONTOS).map(([nome, [x, y]]) => (
            <circle key={nome} cx={x} cy={y} r={5 + borda} fill={cor} />
          ))}
        </g>
      ))}
    </svg>
  );
}
