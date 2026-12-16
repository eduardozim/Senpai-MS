import { screen } from "@testing-library/react";
import { act } from "react";
import { describe, expect, it } from "vitest";

import { CHAVE_TEMA } from "@senpai/ui";

import { montar } from "../src/montar";

describe("montar", () => {
  it("aplica o tema guardado e monta a página em #raiz", async () => {
    window.localStorage.setItem(CHAVE_TEMA, "escuro");
    document.body.innerHTML = '<div id="raiz"></div>';
    await act(async () => {
      await montar(<p>conteudo</p>);
    });
    expect(document.documentElement).toHaveClass("dark");
    expect(screen.getByText("conteudo")).toBeInTheDocument();
  });

  it("sem #raiz é erro de montagem", async () => {
    await expect(montar(<p>x</p>)).rejects.toThrow("#raiz");
  });
});
