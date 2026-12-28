import * as matchers from "@testing-library/jest-dom/matchers";
import { cleanup, configure } from "@testing-library/react";
import { afterEach, expect, vi } from "vitest";

// O primeiro teste de cada arquivo carrega a página sob demanda; com a máquina ocupada, passa do 1 s padrão.
configure({ asyncUtilTimeout: 4000 });

// Registro explícito, como no apps/site (ver o comentário em apps/site/tests/setup.ts).
expect.extend(matchers);

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.localStorage.clear();
  document.documentElement.className = "";
  document.documentElement.lang = "";
  document.body.innerHTML = "";
});
