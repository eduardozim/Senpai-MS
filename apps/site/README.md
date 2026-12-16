# @senpai/site

Site institucional do SenpAI: a homepage e a subpágina de ambientes. Estático, sem API e sem cookies. Criado na F07-02 (#136), decisões Z4 a Z6 em [docs/F07-frontend.md](../../docs/F07-frontend.md).

## Páginas

- **`/` (homepage):** apresentação do produto e o botão "Entrar", que leva a `<sistema>/entrar`. O endereço do sistema de produção vem de `config.json` (`{"sistema": "https://..."}`). Sem o arquivo ou com endereço inválido, o botão fica desligado com um aviso.
- **`/ambientes/`:** só por link direto, com `noindex, nofollow`, sem link em nenhuma página e fora do `robots.txt`. Lista os ambientes de `ambientes.json` (`{"ambientes": [{"id": "dev", "url": "..."}]}`). Os ids aceitos são `dev`, `test` e `homologacao` (ADR 0007); os outros são ignorados.

Os dois JSON ficam em `public/` com os valores de desenvolvimento e são trocados na publicação de cada ambiente, sem novo build.

## Comandos

Na raiz do repositório, depois de `npm ci --ignore-scripts`:

```
npm run dev -w apps/site      # http://localhost:5175
npm run check -w apps/site    # tsc, ESLint, Prettier e Vitest (mínimo de 80%)
npm run build -w apps/site    # dist/ e a conferência scripts/conferir-dist.mjs
```

- **CSP:** entra só no build, como `<meta>` (`plugins/csp.ts`). O servidor de desenvolvimento do Vite usa scripts inline e seria bloqueado.
- **`scripts/conferir-dist.mjs`:** confere no `dist` a CSP nas duas páginas, o `noindex` só na subpágina, o `robots.txt` sem ambientes, a ausência de sitemap e de script inline.
