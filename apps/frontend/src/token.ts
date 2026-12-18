import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router";

/**
 * Lê o `token` dos links dos e-mails e o tira da barra de endereços na hora (decisão AA9): ele fica só na memória da
 * tela, não vai para o histórico, para logs nem para outros sites (a página tem `Referrer-Policy: no-referrer`).
 */
export function useTokenDaUrl(): string | null {
  const local = useLocation();
  const navegar = useNavigate();
  const [token] = useState(() => new URLSearchParams(local.search).get("token"));

  useEffect(() => {
    if (new URLSearchParams(local.search).has("token")) {
      void navegar(local.pathname, { replace: true });
    }
  }, [local.pathname, local.search, navegar]);

  return token === null || token.trim() === "" ? null : token;
}
