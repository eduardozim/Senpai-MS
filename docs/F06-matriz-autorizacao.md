# Matriz de autorização da API

> Gerado de `apps/backend/tests/matriz_autorizacao.py` com `python tests/matriz_autorizacao.py`, em `apps/backend`. Não edite à mão: `test_documento_da_matriz` confere que o documento e a tabela batem, e `test_autorizacao_em_massa` chama cada operação do OpenAPI com cada persona e confere o resultado (F06-08b, #126; decisões U4, V8 e V9).

Mudar uma linha muda uma regra de acesso: exige aprovação do responsável pelo produto.

## Personas

- **Anônimo:** sem sessão.
- **Sem vínculo:** conta completa, sem vínculo com dojo.
- **Kendoca:** kendoca do dojo A, titular dos recursos usados.
- **Outro kendoca:** outro kendoca do dojo A.
- **Professor:** professor do dojo A, com quem o kendoca compartilhou as análises e os vídeos.
- **Gestor:** gestor do dojo A, sem compartilhamento.
- **Gestor de B:** gestor do dojo B.
- **Admin:** administrador da plataforma, sem vínculo com o dojo A.
- **Responsável:** responsável por um menor que é kendoca do dojo A; titular das rotas `/responsaveis/menores/{menor_id}`.

## Legenda

- **sim:** permitido. A resposta não é 401, 403, 404 nem 5xx; um 409, 422 ou 429 conta como permitido, porque a recusa veio de outra regra.
- **401:** `nao-autenticado`.
- **403:** `sem-permissao`.
- **404:** `nao-encontrado`: o recurso não aparece para quem não tem acesso.
- **Outro código:** o código exato do problema (RFC 9457).

## Matriz

| Operação | Anônimo | Sem vínculo | Kendoca | Outro kendoca | Professor | Gestor | Gestor de B | Admin | Responsável |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `GET /health` | sim | sim | sim | sim | sim | sim | sim | sim | sim |
| `GET /ready` | sim | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /auth/cadastro` | sim | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /auth/email/confirmar` | sim | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /auth/login` | sim | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /auth/mfa/configurar` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /auth/mfa/ativar` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /auth/mfa/verificar` | 401 | `codigo-mfa-invalido` | `codigo-mfa-invalido` | `codigo-mfa-invalido` | `codigo-mfa-invalido` | `codigo-mfa-invalido` | `codigo-mfa-invalido` | `codigo-mfa-invalido` | `codigo-mfa-invalido` |
| `POST /auth/mfa/celular/desafio` | 401 | `celular-nao-encontrado` | `celular-nao-encontrado` | `celular-nao-encontrado` | `celular-nao-encontrado` | `celular-nao-encontrado` | `celular-nao-encontrado` | `celular-nao-encontrado` | `celular-nao-encontrado` |
| `POST /auth/mfa/celular/verificar` | 401 | `desafio-vencido` | `desafio-vencido` | `desafio-vencido` | `desafio-vencido` | `desafio-vencido` | `desafio-vencido` | `desafio-vencido` | `desafio-vencido` |
| `POST /auth/recuperacao` | sim | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /auth/recuperacao/concluir` | sim | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /auth/exclusao/cancelar` | sim | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /auth/logout` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `GET /auth/sessoes` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `DELETE /auth/sessoes/{sessao_id}` | 401 | `sessao-nao-encontrada` | sim | `sessao-nao-encontrada` | `sessao-nao-encontrada` | `sessao-nao-encontrada` | `sessao-nao-encontrada` | `sessao-nao-encontrada` | `sessao-nao-encontrada` |
| `GET /me` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `PATCH /me` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /dojos` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /dojos/{dojo_id}` | 401 | 404 | sim | sim | sim | sim | 404 | sim | 404 |
| `PATCH /dojos/{dojo_id}` | 401 | 404 | 403 | 403 | 403 | sim | 404 | sim | 404 |
| `POST /dojos/{dojo_id}/convites` | 401 | 404 | 403 | 403 | sim | sim | 404 | sim | 404 |
| `GET /dojos/{dojo_id}/convites` | 401 | 404 | 403 | 403 | 403 | sim | 404 | sim | 404 |
| `GET /dojos/{dojo_id}/perfis` | 401 | 404 | 403 | 403 | 403 | sim | 404 | sim | 404 |
| `DELETE /dojos/{dojo_id}/convites/{convite_id}` | 401 | 404 | 403 | 403 | 403 | sim | 404 | sim | 404 |
| `GET /dojos/{dojo_id}/membros` | 401 | 404 | 403 | 403 | sim | sim | 404 | sim | 404 |
| `GET /dojos/{dojo_id}/contas` | 401 | 404 | 403 | 403 | 403 | sim | 404 | sim | 404 |
| `PUT /dojos/{dojo_id}/membros/{usuario_id}/graduacao` | 401 | 404 | 403 | 403 | 403 | sim | 404 | sim | 404 |
| `PATCH /dojos/{dojo_id}/vinculos/{vinculo_id}` | 401 | 404 | 403 | 403 | 403 | sim | 404 | sim | 404 |
| `DELETE /dojos/{dojo_id}/vinculos/{vinculo_id}` | 401 | 404 | 403 | 403 | 403 | sim | 404 | sim | 404 |
| `POST /convites/aceitar` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /dojos/{dojo_id}/sessoes` | 401 | 404 | sim | sim | 403 | 403 | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/sessoes` | 401 | 404 | sim | sim | sim | sim | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/sessoes/{sessao_id}` | 401 | 404 | sim | 403 | sim | 403 | 404 | 404 | 404 |
| `PATCH /dojos/{dojo_id}/sessoes/{sessao_id}` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `POST /dojos/{dojo_id}/sessoes/{sessao_id}/videos` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `POST /dojos/{dojo_id}/sessoes/{sessao_id}/poses` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `POST /dojos/{dojo_id}/sessoes/{sessao_id}/transmissoes` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/transmissoes/{transmissao_id}` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `POST /dojos/{dojo_id}/transmissoes/{transmissao_id}/cancelar` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `PUT /dojos/{dojo_id}/transmissoes/{transmissao_id}/fonte-rtsp` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `DELETE /dojos/{dojo_id}/transmissoes/{transmissao_id}/fonte-rtsp` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `POST /dojos/{dojo_id}/transmissoes/{transmissao_id}/fonte-rtsp/token` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `POST /me/celulares` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `GET /me/celulares` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `DELETE /me/celulares/{celular_id}` | 401 | `celular-nao-encontrado` | sim | `celular-nao-encontrado` | `celular-nao-encontrado` | `celular-nao-encontrado` | `celular-nao-encontrado` | `celular-nao-encontrado` | `celular-nao-encontrado` |
| `GET /me/cameras` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `PUT /me/cameras/{camera_id}` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `DELETE /me/cameras/{camera_id}` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `PATCH /dojos/{dojo_id}/videos/{video_id}` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `POST /dojos/{dojo_id}/videos/{video_id}/concluir` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/videos/{video_id}/url` | 401 | 404 | sim | 403 | sim | 403 | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/poses/{pose_id}/url` | 401 | 404 | sim | 403 | sim | 403 | 404 | 404 | 404 |
| `DELETE /dojos/{dojo_id}/videos/{video_id}` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `PUT /objetos/{token}` | sim | sim | sim | sim | sim | sim | sim | sim | sim |
| `GET /objetos/{token}` | sim | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /dojos/{dojo_id}/sessoes/{sessao_id}/analises` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/tarefas/{tarefa_id}` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `POST /dojos/{dojo_id}/tarefas/{tarefa_id}/cancelar` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/analises/{analise_id}` | 401 | 404 | sim | 403 | sim | 403 | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/analises/{analise_id}/eventos` | 401 | 404 | sim | 403 | sim | 403 | 404 | 404 | 404 |
| `POST /dojos/{dojo_id}/analises/{analise_id}/correcoes` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `POST /dojos/{dojo_id}/sessoes/{sessao_id}/analise-fundida` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/historico` | 401 | 404 | sim | sim | sim | sim | 404 | 404 | 404 |
| `POST /dojos/{dojo_id}/compartilhamentos` | 401 | 404 | sim | sim | 403 | 403 | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/compartilhamentos` | 401 | 404 | sim | sim | sim | sim | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/compartilhamentos/recebidos` | 401 | 404 | 403 | 403 | sim | sim | 404 | 404 | 404 |
| `DELETE /dojos/{dojo_id}/compartilhamentos/{compartilhamento_id}` | 401 | 404 | sim | 403 | 403 | 403 | 404 | 404 | 404 |
| `POST /dojos/{dojo_id}/eventos/{evento_id}/revisoes` | 401 | 404 | 403 | 403 | sim | 403 | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/eventos/{evento_id}/revisoes` | 401 | 404 | sim | 403 | sim | 403 | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/revisoes/recebidas` | 401 | 404 | sim | sim | sim | sim | 404 | 404 | 404 |
| `POST /dojos/{dojo_id}/atividades` | 401 | 404 | 403 | 403 | sim | sim | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/atividades` | 401 | 404 | sim | sim | sim | sim | 404 | 404 | 404 |
| `DELETE /dojos/{dojo_id}/atividades/{atividade_id}` | 401 | 404 | 403 | 403 | sim | sim | 404 | 404 | 404 |
| `POST /dojos/{dojo_id}/kendocas/{kendoca_id}/metas` | 401 | 404 | 403 | 403 | sim | 403 | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/metas` | 401 | 404 | sim | sim | sim | sim | 404 | 404 | 404 |
| `PATCH /dojos/{dojo_id}/metas/{meta_id}` | 401 | 404 | 403 | 403 | sim | 403 | 404 | 404 | 404 |
| `POST /dojos/{dojo_id}/kendocas/{kendoca_id}/pareceres` | 401 | 404 | 403 | 403 | sim | 403 | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/pareceres` | 401 | 404 | sim | sim | sim | sim | 404 | 404 | 404 |
| `GET /termos` | sim | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /dojos/{dojo_id}/consentimentos` | 401 | 404 | sim | sim | 403 | 403 | 404 | 404 | 404 |
| `GET /dojos/{dojo_id}/consentimentos` | 401 | 404 | sim | sim | 403 | 403 | 404 | 404 | 404 |
| `DELETE /dojos/{dojo_id}/consentimentos/{consentimento_id}` | 401 | 404 | sim | 404 | 403 | 403 | 404 | 404 | 404 |
| `GET /me/consentimentos` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /me/consentimentos` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `DELETE /me/consentimentos/{consentimento_id}` | 401 | 404 | sim | 404 | 404 | 404 | 404 | 404 | 404 |
| `GET /me/preparacao/backup/versao` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `GET /me/preparacao/backup` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `PUT /me/preparacao/backup` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /me/preparacao/fotos` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /me/preparacao/fotos/{foto_id}/concluir` | 401 | 404 | sim | 404 | 404 | 404 | 404 | 404 | 404 |
| `POST /me/preparacao/ia/fichas` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /me/preparacao/ia/leituras` | 401 | 404 | sim | 404 | 404 | 404 | 404 | 404 | 404 |
| `GET /me/tarefas/{tarefa_id}` | 401 | 404 | sim | 404 | 404 | 404 | 404 | 404 | 404 |
| `POST /me/tarefas/{tarefa_id}/cancelar` | 401 | 404 | sim | 404 | 404 | 404 | 404 | 404 | 404 |
| `POST /responsaveis/confirmar` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `GET /responsaveis/menores` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `GET /responsaveis/menores/{menor_id}` | 401 | 404 | 404 | 404 | 404 | 404 | 404 | 404 | sim |
| `POST /responsaveis/menores/{menor_id}/dojos/{dojo_id}/consentimentos` | 401 | 404 | 404 | 404 | 404 | 404 | 404 | 404 | sim |
| `DELETE /responsaveis/menores/{menor_id}/dojos/{dojo_id}/consentimentos/{consentimento_id}` | 401 | 404 | 404 | 404 | 404 | 404 | 404 | 404 | sim |
| `POST /me/exportacao` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `GET /me/exportacoes` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `GET /me/exportacoes/{exportacao_id}/url` | 401 | 404 | sim | 404 | 404 | 404 | 404 | 404 | 404 |
| `POST /me/exclusao` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /me/mfa/reiniciar` | 401 | sim | sim | sim | sim | sim | sim | sim | sim |
| `POST /responsaveis/menores/{menor_id}/exportacao` | 401 | 404 | 404 | 404 | 404 | 404 | 404 | 404 | sim |
| `GET /responsaveis/menores/{menor_id}/exportacoes` | 401 | 404 | 404 | 404 | 404 | 404 | 404 | 404 | sim |
| `GET /responsaveis/menores/{menor_id}/exportacoes/{exportacao_id}/url` | 401 | 404 | 404 | 404 | 404 | 404 | 404 | 404 | sim |
| `POST /responsaveis/menores/{menor_id}/exclusao` | 401 | 404 | 404 | 404 | 404 | 404 | 404 | 404 | sim |
| `GET /admin/dojos` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/contas` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/auditoria` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/perfis` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/configuracoes` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `PUT /admin/configuracoes` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/perfis` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `PATCH /admin/perfis/{perfil_id}` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `DELETE /admin/perfis/{perfil_id}` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `PUT /admin/perfis/{perfil_id}/permissoes/{permissao}` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/usuarios/{usuario_id}/suspender` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/usuarios/{usuario_id}/reativar` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/usuarios/{usuario_id}/mfa/reiniciar` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/laboratorio/fontes` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/fontes` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `PUT /admin/laboratorio/fontes/{fonte_id}` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `DELETE /admin/laboratorio/fontes/{fonte_id}` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/laboratorio/fontes/{fonte_id}/licencas` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/fontes/{fonte_id}/licencas` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/licencas/{licenca_id}/aplicar` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/licencas/{licenca_id}/retirar` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/laboratorio/videos` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/videos` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/videos/{video_id}/retirar` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/videos/{video_id}/liberar` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/laboratorio/manifesto` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/videos/procurar` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `PUT /admin/laboratorio/videos/{video_id}/nao-serve` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `DELETE /admin/laboratorio/videos/{video_id}/nao-serve` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/videos/{video_id}/extracao` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `PUT /admin/laboratorio/extracoes/{extracao_id}/pedacos/{numero}` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/extracoes/{extracao_id}/concluir` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/extracoes/{extracao_id}/arquivo-ilegivel` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/extracoes/{extracao_id}/cancelar` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/laboratorio/acompanhamentos` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/laboratorio/extracoes/{extracao_id}/quadros` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `PUT /admin/laboratorio/extracoes/{extracao_id}/lados` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `PUT /admin/laboratorio/extracoes/{extracao_id}/lutadores` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/extracoes/{extracao_id}/acompanhar` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/extracoes/{extracao_id}/refazer` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/extracoes/{extracao_id}/sugestoes` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/laboratorio/extracoes/{extracao_id}/sugestoes` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/curadoria/fila` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/curadoria/respostas` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/curadoria/respostas/{resposta_id}/corrigir` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/curadoria/marcas` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/curadoria/marcas/{resposta_id}/corrigir` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/curadoria/marcas/{resposta_id}/apagar` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/extracoes/{extracao_id}/marcas` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/extracoes/{extracao_id}/assistido` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/laboratorio/canais` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/canais` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/canais/{canal_id}/autorizar` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/canais/{canal_id}/rejeitar` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/laboratorio/buscas` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/buscas` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/buscas/{busca_id}/cancelar` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/laboratorio/ajustes` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `PUT /admin/laboratorio/ajustes` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/laboratorio/coletor` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /admin/laboratorio/coletor/chave` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `DELETE /admin/laboratorio/coletor/chave` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/laboratorio/conta` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `PUT /admin/laboratorio/conta` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `DELETE /admin/laboratorio/conta` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `GET /admin/laboratorio/regulamentos` | 401 | 403 | 403 | 403 | 403 | 403 | 403 | sim | 403 |
| `POST /coletor/buscas/proxima` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` |
| `POST /coletor/buscas/{busca_id}/achados` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` |
| `POST /coletor/buscas/{busca_id}/canais/{canal_id}/identificar` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` |
| `GET /coletor/buscas/{busca_id}/downloads` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` |
| `POST /coletor/buscas/{busca_id}/downloads` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` |
| `POST /coletor/buscas/{busca_id}/falhas` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` |
| `GET /coletor/buscas/{busca_id}/conta` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` |
| `POST /coletor/buscas/{busca_id}/conta/resultado` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` |
| `POST /coletor/buscas/{busca_id}/encerrar` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` |
| `PUT /coletor/regulamentos/{codigo}` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` | `chave-invalida` |

## Notas por operação

- `POST /auth/cadastro`: Pública. O teste manda um corpo inválido (422): confere que nenhuma barreira de autenticação a fecha, sem gastar o limite por IP.
- `POST /auth/email/confirmar`: Pública. O teste manda um corpo inválido (422): confere que nenhuma barreira de autenticação a fecha, sem gastar o limite por IP.
- `POST /auth/login`: Pública. O teste manda um corpo inválido (422): confere que nenhuma barreira de autenticação a fecha, sem gastar o limite por IP.
- `POST /auth/mfa/configurar`: Só com a sessão à espera do MFA; o teste abre uma, com login, para cada persona.
- `POST /auth/mfa/ativar`: Só com a sessão à espera do MFA; o teste abre uma, com login, para cada persona.
- `POST /auth/mfa/verificar`: Com um código errado: `codigo-mfa-invalido` (401) para quem tem a sessão à espera do MFA.
- `POST /auth/mfa/celular/desafio`: Só pelo app, com a sessão à espera do MFA. O celular não existe: `celular-nao-encontrado` (404).
- `POST /auth/mfa/celular/verificar`: Só pelo app, com a sessão à espera do MFA, sem ter pedido o desafio: `desafio-vencido` (401).
- `POST /auth/recuperacao`: Pública. O teste manda um corpo inválido (422): confere que nenhuma barreira de autenticação a fecha, sem gastar o limite por IP.
- `POST /auth/recuperacao/concluir`: Pública. O teste manda um corpo inválido (422): confere que nenhuma barreira de autenticação a fecha, sem gastar o limite por IP.
- `POST /auth/exclusao/cancelar`: Pública. O teste manda um corpo inválido (422): confere que nenhuma barreira de autenticação a fecha, sem gastar o limite por IP.
- `POST /auth/logout`: Numa sessão a mais da própria persona, criada para a chamada.
- `DELETE /auth/sessoes/{sessao_id}`: Uma sessão a mais do kendoca, criada para cada chamada: a de outra pessoa responde `sessao-nao-encontrada` (404).
- `POST /convites/aceitar`: Com um token fictício: a recusa vem do token, não da autorização.
- `GET /dojos/{dojo_id}/sessoes`: As listas do dojo respondem a todo membro, filtradas pelo que cada um pode ver; o filtro é conferido nos testes de cada etapa, não aqui.
- `POST /me/celulares`: Só pelo app (`so-no-app`, 403, fora dele). O teste manda um corpo inválido (422): confere que nenhuma barreira de autenticação a fecha.
- `DELETE /me/celulares/{celular_id}`: Um celular novo do kendoca a cada chamada: para as outras personas ele não existe (404).
- `PUT /me/cameras/{camera_id}`: Só pelo app (`so-no-app`, 403, fora dele); o teste manda o cabeçalho do cliente. A câmera é da própria persona, mesmo com o id igual ao de outra conta.
- `DELETE /me/cameras/{camera_id}`: Só pelo app (`so-no-app`, 403, fora dele); o teste manda o cabeçalho do cliente. A câmera é da própria persona, mesmo com o id igual ao de outra conta.
- `PUT /objetos/{token}`: A URL temporária é a credencial (F06-05): quem a tem envia ou baixa, com ou sem sessão.
- `GET /objetos/{token}`: A URL temporária é a credencial (F06-05): quem a tem envia ou baixa, com ou sem sessão.
- `GET /dojos/{dojo_id}/tarefas/{tarefa_id}`: A tarefa é de quem pediu a análise: o professor com compartilhamento vê a análise e os eventos, não a tarefa.
- `DELETE /me/consentimentos/{consentimento_id}`: O consentimento pessoal do kendoca: para as outras personas ele não existe.
- `GET /me/preparacao/backup/versao`: Cada persona grava antes o próprio backup; quem ainda não tem recebe 404, que não é recusa.
- `GET /me/preparacao/backup`: Cada persona grava antes o próprio backup; quem ainda não tem recebe 404, que não é recusa.
- `POST /me/preparacao/fotos`: Cada persona concede antes o consentimento `preparacao-ia`; a foto é dela.
- `POST /me/preparacao/fotos/{foto_id}/concluir`: Com uma foto enviada do kendoca, nova a cada chamada: para as outras personas ela não existe.
- `POST /me/preparacao/ia/fichas`: Com o provedor `falso` e o consentimento `preparacao-ia` de cada persona; o pedido é dela.
- `POST /me/preparacao/ia/leituras`: Com uma foto enviada do kendoca, nova a cada chamada: para as outras personas ela não existe.
- `GET /me/tarefas/{tarefa_id}`: Uma tarefa de IA do kendoca: para as outras personas ela não existe.
- `POST /me/tarefas/{tarefa_id}/cancelar`: Uma tarefa de IA do kendoca: para as outras personas ela não existe.
- `POST /responsaveis/confirmar`: Com um token fictício: a recusa vem do token, não da autorização.
- `POST /me/exclusao`: Por último, com a senha e um código de recuperação: a conta de cada persona entra em exclusão pendente.
- `POST /me/mfa/reiniciar`: Numa sessão a mais da persona, com a senha e um código de recuperação; depois, o teste devolve o MFA e as sessões dela.
- `POST /admin/usuarios/{usuario_id}/mfa/reiniciar`: Uma conta avulsa com MFA ativo, nova a cada chamada.
- `DELETE /admin/laboratorio/fontes/{fonte_id}`: Uma fonte sem vídeos, nova a cada chamada.
- `POST /admin/laboratorio/licencas/{licenca_id}/aplicar`: Um registro do laboratório, novo a cada chamada.
- `POST /admin/laboratorio/licencas/{licenca_id}/retirar`: Um registro do laboratório, novo a cada chamada.
- `POST /admin/laboratorio/videos/{video_id}/retirar`: Um registro do laboratório, novo a cada chamada.
- `POST /admin/laboratorio/videos/{video_id}/liberar`: Um vídeo novo, sem bloqueio do legado: o administrador recebe `video-sem-bloqueio` (409), que não é recusa de acesso.
- `PUT /admin/laboratorio/videos/{video_id}/nao-serve`: Um vídeo novo a cada chamada.
- `DELETE /admin/laboratorio/videos/{video_id}/nao-serve`: Um vídeo novo, sem a marca: o administrador recebe `video-sem-marca` (409), que não é recusa de acesso.
- `POST /admin/laboratorio/videos/{video_id}/extracao`: Um vídeo novo, sem licença: o administrador recebe `extracao-bloqueada` (409), que não é recusa de acesso.
- `PUT /admin/laboratorio/extracoes/{extracao_id}/pedacos/{numero}`: Uma extração nova a cada chamada, com um quadro sintético.
- `POST /admin/laboratorio/extracoes/{extracao_id}/concluir`: Uma extração aberta, nova a cada chamada.
- `POST /admin/laboratorio/extracoes/{extracao_id}/arquivo-ilegivel`: Uma extração aberta, nova a cada chamada.
- `POST /admin/laboratorio/extracoes/{extracao_id}/cancelar`: Uma extração aberta, nova a cada chamada.
- `GET /admin/laboratorio/extracoes/{extracao_id}/quadros`: Uma extração aberta, nova a cada chamada: o administrador recebe `extracao-nao-concluida` (409), que não é recusa de acesso.
- `PUT /admin/laboratorio/extracoes/{extracao_id}/lutadores`: Uma extração aberta, nova a cada chamada: o administrador recebe `extracao-nao-concluida` (409), que não é recusa de acesso.
- `POST /admin/laboratorio/extracoes/{extracao_id}/acompanhar`: Uma extração aberta, nova a cada chamada: o administrador recebe `extracao-nao-concluida` (409), que não é recusa de acesso.
- `POST /admin/laboratorio/extracoes/{extracao_id}/refazer`: Uma extração aberta, nova a cada chamada: o administrador recebe `extracao-nao-concluida` (409), que não é recusa de acesso.
- `POST /admin/laboratorio/extracoes/{extracao_id}/sugestoes`: Uma extração aberta, nova a cada chamada: o administrador recebe `extracao-nao-concluida` (409), que não é recusa de acesso.
- `POST /admin/laboratorio/curadoria/fila`: Só lê, com a lista de vídeos vazia; é POST porque a lista pode ser longa.
- `POST /admin/laboratorio/curadoria/respostas`: Um golpe de um vídeo sem licença, novo a cada chamada: o administrador recebe `extracao-bloqueada` (409), que não é recusa de acesso.
- `POST /admin/laboratorio/curadoria/respostas/{resposta_id}/corrigir`: Um golpe de um vídeo sem licença, novo a cada chamada: o administrador recebe `extracao-bloqueada` (409), que não é recusa de acesso.
- `POST /admin/laboratorio/curadoria/marcas`: Só lê, com a lista de vídeos vazia; é POST porque a lista pode ser longa.
- `POST /admin/laboratorio/curadoria/marcas/{resposta_id}/corrigir`: Um golpe de um vídeo sem licença, novo a cada chamada: o administrador recebe `extracao-bloqueada` (409), que não é recusa de acesso.
- `POST /admin/laboratorio/curadoria/marcas/{resposta_id}/apagar`: Um golpe de um vídeo sem licença, novo a cada chamada: o administrador recebe `extracao-bloqueada` (409), que não é recusa de acesso.
- `POST /admin/laboratorio/extracoes/{extracao_id}/marcas`: Um golpe de um vídeo sem licença, novo a cada chamada: o administrador recebe `extracao-bloqueada` (409), que não é recusa de acesso.
- `POST /admin/laboratorio/extracoes/{extracao_id}/assistido`: Um golpe de um vídeo sem licença, novo a cada chamada: o administrador recebe `extracao-bloqueada` (409), que não é recusa de acesso.
- `DELETE /admin/laboratorio/coletor/chave`: A chave é criada antes de cada chamada.
- `PUT /admin/laboratorio/conta`: Com um arquivo sem cookies: o administrador recebe `cookies-invalidos` (422), que não é recusa de acesso.
- `DELETE /admin/laboratorio/conta`: A conta de download é gravada antes de cada chamada, com um conteúdo fictício.
- `POST /coletor/buscas/proxima`: Só com a chave do coletor (F09, #299); nenhuma sessão entra, nem a do administrador.
- `POST /coletor/buscas/{busca_id}/achados`: Só com a chave do coletor (F09, #299); nenhuma sessão entra, nem a do administrador.
- `POST /coletor/buscas/{busca_id}/canais/{canal_id}/identificar`: Só com a chave do coletor (F09, #299); nenhuma sessão entra, nem a do administrador.
- `GET /coletor/buscas/{busca_id}/downloads`: Só com a chave do coletor (F09, #299); nenhuma sessão entra, nem a do administrador.
- `POST /coletor/buscas/{busca_id}/downloads`: Só com a chave do coletor (F09, #299); nenhuma sessão entra, nem a do administrador.
- `POST /coletor/buscas/{busca_id}/falhas`: Só com a chave do coletor (F09, #299); nenhuma sessão entra, nem a do administrador.
- `GET /coletor/buscas/{busca_id}/conta`: Só com a chave do coletor (F09, #299); nenhuma sessão entra, nem a do administrador.
- `POST /coletor/buscas/{busca_id}/conta/resultado`: Só com a chave do coletor (F09, #299); nenhuma sessão entra, nem a do administrador.
- `POST /coletor/buscas/{busca_id}/encerrar`: Só com a chave do coletor (F09, #299); nenhuma sessão entra, nem a do administrador.
- `PUT /coletor/regulamentos/{codigo}`: Só com a chave do coletor (F09, #299); nenhuma sessão entra, nem a do administrador.

## Divergências conhecidas da matriz proposta

- **Consentimentos (serviço e treino):** a matriz proposta diz “próprio” para todos os papéis. Na F06-07c1 os consentimentos ficaram por dojo e só do kendoca, porque só ele envia vídeo: professor e gestor recebem `sem-permissao`. Decisão registrada em F06-backend-apis.md.
- **Responsável:** a matriz proposta diz “menor” para ver sessões, análises, eventos, metas e histórico e para compartilhar. Hoje o responsável só alcança o perfil, os vínculos, os consentimentos, a exportação e a exclusão do menor, pelas rotas `/responsaveis/menores/{menor_id}`; nas rotas do dojo recebe `nao-encontrado`. Ver os dados do menor pelas rotas de sempre ficou para outra etapa (respostas de 2026-12-16).
- **Administrador:** a matriz proposta diz “S” para convidar e gerir vínculos e ver membros (metadados), e “N” para sessões, vídeos e análises; é o que a tabela confere. A lista de todos os dojos (`GET /admin/dojos`) e a suspensão vieram na F06-08b (V1 a V6). A auditoria é só dele, por `GET /admin/auditoria`: o gestor perdeu a do dojo na etapa 3b da #281 (AU2).
- **Permissões do perfil:** a tabela vale com todas as permissões ligadas, que é o padrão, e é o teto. Desde a etapa 4b da #281, o administrador pode desligar algumas do professor e do gestor; quem fica sem a permissão recebe `sem-permissao`. `test_permissoes.py` confere cada uma. Desde a etapa 4c, também há perfis criados pelo administrador, sempre com menos que o papel de origem (`test_perfis_criados.py`).

## Limites do teste

- O teste confere a barreira de autorização de cada operação, não o conteúdo das respostas permitidas: o filtro das listas e o isolamento entre dojos têm testes próprios em cada etapa.
- As rotas públicas recebem um corpo inválido, para não gastar os limites por IP nem criar contas.
- Os recursos são os do kendoca do dojo A e os do menor; uma persona com outros recursos (por exemplo, o outro kendoca com as próprias sessões) é coberta pelos testes de cada etapa.
- Os WebSockets do progresso (`/api/v1/ws`) e da transmissão ao vivo (`/api/v1/ws/transmissoes/{id}`) não estão no OpenAPI e ficam fora desta tabela; têm testes próprios.
