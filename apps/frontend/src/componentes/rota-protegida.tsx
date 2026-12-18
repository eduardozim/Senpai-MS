import { Navigate, useLocation } from "react-router";

import { semSessao } from "../api/cliente";
import { usePerfil } from "../api/consultas";
import { enderecoEntrar } from "../navegacao";
import { Carregando, FalhaAoCarregar } from "./estados";
import { Estrutura } from "./estrutura";

/** Telas que exigem sessão: sem ela, vai para /entrar e volta depois (decisão AA6). */
export function RotaProtegida() {
  const local = useLocation();
  const perfil = usePerfil();

  if (perfil.isPending) {
    return <Carregando />;
  }
  if (perfil.isError) {
    if (semSessao(perfil.error)) {
      return <Navigate to={enderecoEntrar(`${local.pathname}${local.search}`)} replace />;
    }
    return <FalhaAoCarregar erro={perfil.error} tentar={() => void perfil.refetch()} />;
  }
  return <Estrutura perfil={perfil.data} />;
}
