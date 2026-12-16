import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import {
  aplicarTema,
  armazenamento,
  CONSULTA_ESCURO,
  gravarTema,
  lerTema,
  sistemaEscuro,
  temaEfetivo,
  type Tema,
  type TemaEfetivo,
} from "./tema";

export interface EstadoTema {
  tema: Tema;
  efetivo: TemaEfetivo;
  escolher: (tema: Tema) => void;
}

const ContextoTema = createContext<EstadoTema | null>(null);

export function ProvedorTema({ children, janela = window }: { children: ReactNode; janela?: Window }) {
  const [tema, setTema] = useState<Tema>(() => lerTema(armazenamento(janela)));
  const [escuro, setEscuro] = useState(() => sistemaEscuro(janela));

  useEffect(() => {
    if (typeof janela.matchMedia !== "function") {
      return undefined;
    }
    const consulta = janela.matchMedia(CONSULTA_ESCURO);
    const mudou = (evento: MediaQueryListEvent) => {
      setEscuro(evento.matches);
    };
    consulta.addEventListener("change", mudou);
    return () => {
      consulta.removeEventListener("change", mudou);
    };
  }, [janela]);

  const efetivo = temaEfetivo(tema, escuro);
  useEffect(() => {
    aplicarTema(janela.document.documentElement, efetivo);
  }, [janela, efetivo]);

  const escolher = useCallback(
    (novo: Tema) => {
      gravarTema(armazenamento(janela), novo);
      setTema(novo);
    },
    [janela],
  );

  const valor = useMemo(() => ({ tema, efetivo, escolher }), [tema, efetivo, escolher]);
  return <ContextoTema.Provider value={valor}>{children}</ContextoTema.Provider>;
}

export function useTema(): EstadoTema {
  const estado = useContext(ContextoTema);
  if (estado === null) {
    throw new Error("useTema precisa de um ProvedorTema acima");
  }
  return estado;
}
