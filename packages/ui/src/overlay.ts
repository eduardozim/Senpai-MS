/**
 * Estilo do esqueleto de pose desenhado sobre o vídeo (identidade visual v2.0, #175, ADR 0015, decisão 7).
 *
 * O mesmo nos dois temas, porque o vídeo tem sempre fundo escuro: linhas e pontos em Bambu Shinai com contorno
 * `#101827` a 60%, para aparecer sobre qualquer imagem. As espessuras são em pixels da tela (o manual pede ao menos
 * 2 dp); quem desenha num canvas maior ou menor que a tela multiplica pela escala.
 *
 * `tracejado` é o traço dos trechos de baixa confiança (handoff v2.1; ADR 0015, decisão 10): 6 px de traço e 4 px de
 * vão, também medidos na tela.
 */
export const OVERLAY = {
  linha: "#c8a97e",
  contorno: "rgba(16, 24, 39, 0.6)",
  espessuraLinha: 2.5,
  espessuraContorno: 5,
  tracejado: [6, 4],
} as const;
