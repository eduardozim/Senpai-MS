/**
 * Estilo do esqueleto de pose desenhado sobre o vídeo (identidade visual v2.0, #175, ADR 0015, decisão 7).
 *
 * O mesmo nos dois temas, porque o vídeo tem sempre fundo escuro: linhas e pontos em Bambu Shinai com contorno
 * `#101827` a 60%, para aparecer sobre qualquer imagem. As espessuras são em pixels da tela (o manual pede ao menos
 * 2 dp); quem desenha num canvas maior ou menor que a tela multiplica pela escala.
 */
export const OVERLAY = {
  linha: "#c8a97e",
  contorno: "rgba(16, 24, 39, 0.6)",
  espessuraLinha: 2.5,
  espessuraContorno: 5,
} as const;
