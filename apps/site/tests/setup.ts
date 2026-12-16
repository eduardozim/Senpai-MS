import * as matchers from "@testing-library/jest-dom/matchers";
import { cleanup } from "@testing-library/react";
import { afterEach, expect, vi } from "vitest";

// Registra os matchers no mesmo `expect` que os testes importam. Com "@testing-library/jest-dom/vitest", os testes que
// importam @senpai/ui falhavam às vezes com "Invalid Chai property" (causa provável, não confirmada: uma segunda
// instância do vitest carregada pelo link do workspace).
expect.extend(matchers);

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.localStorage.clear();
  document.documentElement.className = "";
  document.documentElement.lang = "";
  document.body.innerHTML = "";
});
