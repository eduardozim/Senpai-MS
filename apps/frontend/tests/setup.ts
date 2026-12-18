import * as matchers from "@testing-library/jest-dom/matchers";
import { cleanup } from "@testing-library/react";
import { afterEach, expect, vi } from "vitest";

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
