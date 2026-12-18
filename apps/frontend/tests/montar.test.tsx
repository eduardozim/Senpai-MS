import { act, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { montar } from "../src/montar";
import { json } from "./apoio";

function fetchFalso(config: Response) {
  return vi.fn((entrada: RequestInfo | URL) => {
    const endereco = entrada instanceof Request ? entrada.url : String(entrada);
    if (endereco.endsWith("/config.json")) {
      return Promise.resolve(config);
    }
    return Promise.resolve(json(401, { codigo: "nao-autenticado", status: 401, title: "x", type: "about:blank" }));
  });
}

describe("montar", () => {
  it("com configuração válida, abre o sistema (sem sessão, na tela de acesso)", async () => {
    window.history.replaceState(null, "", "/");
    const buscar = fetchFalso(json(200, { ambiente: "test", site: "https://site.exemplo" }));
    vi.stubGlobal("fetch", buscar);
    document.body.innerHTML = '<div id="raiz"></div>';
    await act(async () => {
      await montar(window, buscar);
    });
    expect(await screen.findByRole("heading", { name: "Entrar" })).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent("Ambiente de Teste.");
  });

  it("sem configuração válida, não abre o sistema", async () => {
    document.body.innerHTML = '<div id="raiz"></div>';
    await act(async () => {
      await montar(window, fetchFalso(json(404)));
    });
    expect(screen.getByRole("alert")).toHaveTextContent("Configuração indisponível");
    expect(screen.queryByRole("heading", { name: "Entrar" })).toBeNull();
  });

  it("sem #raiz é erro de montagem", async () => {
    await expect(montar(window, fetchFalso(json(404)))).rejects.toThrow("#raiz");
  });
});
