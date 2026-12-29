import { useEffect, useState } from "react";

const LIMITE_MS = 10 * 60_000;

/**
 * Se alguém mexeu na página nos últimos 10 minutos. Uma tela que se atualiza sozinha para quando ninguém a usa: cada
 * consulta conta como uso da sessão, e ela nunca venceria por inatividade.
 */
export function useEmUso(limiteMs = LIMITE_MS): boolean {
  const [emUso, setEmUso] = useState(true);
  useEffect(() => {
    let prazo: ReturnType<typeof setTimeout> | undefined;
    const usar = () => {
      clearTimeout(prazo);
      setEmUso(true);
      prazo = setTimeout(() => {
        setEmUso(false);
      }, limiteMs);
    };
    usar();
    const eventos = ["pointerdown", "keydown"] as const;
    for (const evento of eventos) {
      window.addEventListener(evento, usar);
    }
    return () => {
      clearTimeout(prazo);
      for (const evento of eventos) {
        window.removeEventListener(evento, usar);
      }
    };
  }, [limiteMs]);
  return emUso;
}
