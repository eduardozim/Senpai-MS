import { createContext, useContext, type ReactNode } from "react";

import type { Config } from "../config";
import type { Cliente } from "./cliente";

interface Contexto {
  cliente: Cliente;
  config: Config;
}

const ContextoSistema = createContext<Contexto | null>(null);

export function ProvedorSistema({ cliente, config, children }: Contexto & { children: ReactNode }) {
  return <ContextoSistema.Provider value={{ cliente, config }}>{children}</ContextoSistema.Provider>;
}

export function useSistema(): Contexto {
  const valor = useContext(ContextoSistema);
  if (valor === null) {
    throw new Error("useSistema precisa de um ProvedorSistema acima");
  }
  return valor;
}
