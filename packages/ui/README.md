# @senpai/ui

Design system do SenpAI, usado pelo site institucional (`apps/site`) e pelo sistema (`apps/frontend`, a partir da F07-03). Criado na F07-02 (#136), decisões Z2 e Z3 em [docs/F07-frontend.md](../../docs/F07-frontend.md).

## O que tem

- **Estilos (`@senpai/ui/estilos.css`):** Tailwind 4, paleta sumi, washi, aka e ai nos temas claro e escuro, e as fontes Inter e Noto Sans JP servidas pela aplicação, sem CDN. O contraste AA (4,5:1) dos pares de texto e fundo é conferido por teste.
- **Tema:** `ProvedorTema`, `useTema` e `aplicarTemaInicial`. Claro, escuro ou do sistema (`prefers-color-scheme`); a escolha fica só no `localStorage` (`senpai.tema`).
- **i18n:** `iniciarI18n` cria uma instância do i18next com PT-BR padrão e de reserva, detecção pelo `localStorage` (`senpai.idioma`) e pelo navegador, e `<html lang>` atualizado. EN e JA têm as mesmas chaves, com os valores em branco até a tradução; um valor em branco mostra o PT-BR.
- **Componentes:** `Botao` (com `asChild`), `SeletorTema`, `SeletorIdioma` e `Marca`.
- **Conferências para testes (`@senpai/ui/qualidade`):** `conferirDicionarios` (mesmas chaves nos três idiomas e PT-BR sem branco) e `textosLiterais` (texto escrito direto no JSX). Não entra no bundle.

## Comandos

Na raiz do repositório, depois de `npm ci --ignore-scripts`:

```
npm run check -w packages/ui
```

Roda o `tsc`, o ESLint, o Prettier e o Vitest, com cobertura mínima de 80%.
