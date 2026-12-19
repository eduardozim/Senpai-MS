import { useState } from "react";
import { Navigate, useLocation } from "react-router";

import { guardarToken, type LinkGuardado } from "../link-guardado";

/**
 * Link de e-mail que exige sessão (decisão BB9): guarda o token na aba e vai, sem ele no endereço, para a tela
 * protegida `destino`. Sem sessão, a rota protegida leva a /entrar e volta para `destino` depois do login.
 */
export function GuardarLink({ tipo, destino }: { tipo: LinkGuardado; destino: string }) {
  const local = useLocation();
  // Guardado antes da primeira renderização, para o token sair do endereço já no primeiro redirecionamento.
  useState(() => {
    const token = new URLSearchParams(local.search).get("token");
    guardarToken(tipo, token === null || token.trim() === "" ? null : token);
    return true;
  });
  return <Navigate to={destino} replace />;
}
