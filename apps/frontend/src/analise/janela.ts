import { useEffect, useState } from "react";

/**
 * Por quantos segundos a página ficou escondida (coberta, minimizada ou atrás de outra aba) enquanto `ativo` valia
 * (#250; J3). Soma todas as vezes e só muda quando a página volta a aparecer.
 */
export function useJanelaEscondida(ativo: boolean): number {
  const [segundos, setSegundos] = useState(0);
  useEffect(() => {
    if (!ativo) {
      return;
    }
    let totalMs = 0;
    let desde = document.hidden ? performance.now() : null;
    const mudou = () => {
      if (document.hidden) {
        desde ??= performance.now();
      } else if (desde !== null) {
        totalMs += performance.now() - desde;
        desde = null;
        setSegundos(Math.round(totalMs / 1000));
      }
    };
    document.addEventListener("visibilitychange", mudou);
    return () => {
      document.removeEventListener("visibilitychange", mudou);
    };
  }, [ativo]);
  return segundos;
}
