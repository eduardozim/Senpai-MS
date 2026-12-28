import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import pt from "../src/locales/pt-BR/sistema.json";
import PERFIS from "../src/perfis-de-usuario.json";
import { montarSistema, PERFIL } from "./apoio";

const ok = (corpo: unknown) => ({ status: 200, corpo });
const historico = ["/admin/perfis"];

describe("perfis de usuários (#281, etapa 4a)", () => {
  it("todo grupo, ação e resposta da tabela tem texto, sem sobras no dicionário", () => {
    const linhas = Object.values(PERFIS).flat();
    expect(Object.keys(pt.perfis.grupos).sort()).toEqual(Object.keys(PERFIS).sort());
    expect(Object.keys(pt.perfis.acoes).sort()).toEqual(linhas.map((linha) => linha.id).sort());
    const respostas = new Set(linhas.flatMap((linha) => Object.values(linha.respostas)));
    expect(Object.keys(pt.perfis.respostas).sort()).toEqual([...respostas].sort());
  });

  it("quem não é administrador vê sem acesso", async () => {
    await montarSistema({ "GET /api/v1/me": ok(PERFIL) }, { historico });
    expect(await screen.findByRole("heading", { name: "Sem acesso à administração" })).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("mostra o que cada perfil pode, sem nada para alterar e sem chamar a API (PU1 e PU4)", async () => {
    const { chamadas } = await montarSistema(
      { "GET /api/v1/me": ok({ ...PERFIL, administrador: true }) },
      { historico },
    );
    expect(await screen.findByRole("heading", { name: "Perfis de usuários" })).toBeInTheDocument();
    const respostas = (tabela: string, acao: string) =>
      within(
        within(screen.getByRole("table", { name: `Permissões: ${tabela}` })).getByRole("row", {
          name: new RegExp(acao),
        }),
      )
        .getAllByRole("cell")
        .map((celula) => celula.textContent.split(":").at(-1));
    const colunas = within(screen.getByRole("table", { name: "Permissões: Dojo" })).getAllByRole("columnheader");
    expect(colunas.map((c) => c.textContent)).toEqual([
      "Ação",
      "Kendoca",
      "Sensei",
      "Gestor",
      "Responsável",
      "Administrador",
    ]);
    expect(respostas("Dojo", "Convidar pessoas")).toEqual(["Não", "Só kendocas", "Sim", "Não", "Sim"]);
    expect(respostas("Análise", "Ver análises")).toEqual([
      "Só o próprio",
      "Só o que compartilharem",
      "Só o que compartilharem",
      "Não",
      "Não",
    ]);
    expect(respostas("Conta e privacidade", "Exportar os dados do menor")).toEqual([
      "Não",
      "Não",
      "Não",
      "Só do menor",
      "Não",
    ]);
    const principal = within(screen.getByRole("main"));
    expect(principal.queryByRole("button")).toBeNull();
    expect(principal.queryByRole("combobox")).toBeNull();
    expect(principal.getByRole("link", { name: "Abrir a lista de dojos" })).toHaveAttribute("href", "/admin/dojos");
    expect(chamadas.some((c) => c.caminho.startsWith("/api/v1/admin"))).toBe(false);
  });
});
