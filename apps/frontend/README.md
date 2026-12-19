# @senpai/frontend

O sistema SenpAI: as telas do produto, com um build só para todos os ambientes. Base e tela de acesso criadas na F07-03 (#138), decisões AA1 a AA12 em [docs/F07-frontend.md](../../docs/F07-frontend.md).

## O que tem (F07-03, F07-04 e F07-05)

- **Configuração por ambiente:** `public/config.json`, com `{"ambiente": "dev" | "test" | "homologacao" | "prod", "site": "https://..."}`, trocado na publicação de cada ambiente. Sem o arquivo ou com ele inválido, o sistema mostra um aviso e não abre.
- **Faixa:** fora de produção, uma faixa fixa mostra o nome do ambiente em todas as telas. O HTML tem `noindex, nofollow` em todos os ambientes e `Referrer-Policy: no-referrer`.
- **Cliente da API:** `src/api/esquema.d.ts` é gerado do `apps/backend/openapi.json` por `npm run api:gerar`, e o CI falha se ele divergir. As chamadas usam o `openapi-fetch`, e os dados do servidor ficam no React Query. Os erros são traduzidos pelo `codigo` (`erros.<codigo>` no dicionário).
- **Telas:**
  - `/entrar`: login e MFA, com QR code gerado no navegador e códigos de recuperação;
  - `/cadastro` e `/recuperar`: criar conta e pedir o link de nova senha;
  - `/confirmar-email`, `/recuperar-senha` e `/cancelar-exclusao`: as telas dos links dos e-mails. O token sai da barra de endereços na hora, e a ação só acontece com o clique;
  - `/conta` (F07-04a): perfil, sessões, consentimentos, compartilhamentos, exportação, exclusão e, para o responsável, os menores;
  - `/responsavel/confirmar`: o token fica só no `sessionStorage` da aba, por até 30 minutos, e a confirmação acontece em `/conta/responsavel`, depois do login;
  - `/dojo/:dojoId` (F07-04b): visão geral, membros, convites e auditoria, com as abas pelos papéis e o seletor do dojo no cabeçalho;
  - `/dojo/:dojoId/atividades`, `/metas` e `/pareceres` (F07-04c): o ensino, para quem tem vínculo com o dojo; professor e gestor escolhem o aluno entre os compartilhamentos recebidos;
  - `/convite`: como `/responsavel/confirmar`, com o aceite em `/convite/aceitar`;
  - `/motor` (F07-05a): prepara o modelo de pose no navegador e mostra o modo (WebGPU ou CPU), a GPU e o motivo do fallback. O modelo só existe no servidor de desenvolvimento (`plugins/modelo-local.ts`); sem ele, a tela avisa que a análise não está disponível;
  - `/dojo/:dojoId/lutas/nova` e `/dojo/:dojoId/treinos/novo` (F07-05b): só para o kendoca do dojo, com o consentimento de serviço. O vídeo é processado no navegador (`src/analise/`), os keypoints vão para a API e a tela acompanha a análise até o resumo. O vídeo só vai junto se a pessoa escolher, com a declaração sobre terceiros;
  - `/`: Início, com o perfil e os vínculos;
  - página para endereço inexistente;
  - rota protegida sem sessão: leva a `/entrar?volta=…`.

## Comandos

Na raiz do repositório, depois de `npm ci --ignore-scripts`:

```bash
npm run dev -w apps/frontend      # http://localhost:5173, com /api encaminhado para a API na 8080
npm run check -w apps/frontend    # tsc, ESLint, Prettier e Vitest (mínimo de 80%)
npm run build -w apps/frontend    # dist/ e a conferência scripts/conferir-dist.mjs
```

- **Tipos da API:** depois de mudar o `openapi.json`, rode `npm ci --ignore-scripts` em `tools/openapi-ts` (só na primeira vez) e `npm run api:gerar -w apps/frontend`. O gerador fica fora dos workspaces porque só aceita o TypeScript 5.
- **E2E (Playwright, local):** veja `docs/SETUP.md`, seção 16.
