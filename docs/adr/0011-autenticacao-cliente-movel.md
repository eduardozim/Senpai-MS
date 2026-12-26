# ADR 0011: autenticação do cliente móvel (SenpAI Mobile)

- **Situação:** aceita (aprovada pelo responsável em 2026-12-21)
- **Data:** 2026-12-21
- **Decisão de:** responsável pelo produto.
- **Issue:** [Senpai_Mobile_Android#1](https://github.com/eduardozim/Senpai_Mobile_Android/issues/1) (trilha "SenpAI Mobile", item A1).
- **Proposta de origem:** `docs/preparacao-fisica/propostas/A1-autenticacao-movel.md`, no repositório do app SenpAI Mobile.

## Contexto

O app Flutter SenpAI Mobile (preparação física do kendoca) usa o Senpai-MS como servidor para a IA e o backup na nuvem. O F07 já registra a intenção de um "aplicativo SenpAI Mobile".

A identidade da F06 ([ADR 0010](0010-backend-e-apis.md), decisões P3 e P5) entrega a sessão só no cookie `senpai_sessao` (HttpOnly, Secure, SameSite=Strict) e confere o `Origin` nas alterações feitas com o cookie. Um app nativo não tem `Origin` confiável nem um cookie jar seguro.

## Decisões

1. **Mesma sessão, outro transporte.**
   - O app usa a sessão opaca que já existe, levada em `Authorization: Bearer <token>`.
   - O token, os estados (`pendente_mfa`, `ativa`), a inatividade, a duração máxima, a revogação e `/auth/sessoes` são os mesmos do navegador.
   - Não há token novo nem migração.
2. **Modo desligado por padrão.**
   - `SENPAI_API_CLIENTE_MOBILE=1` liga o modo, por ambiente ([ADR 0007](0007-ambientes-e-segredos.md)).
   - Desligado, o Bearer é recusado (401 `nao-autenticado`) e tudo funciona como antes.
3. **Identificação do cliente.**
   - Com o modo ligado e `X-Senpai-Cliente: senpai-mobile`, `login`, `mfa/ativar` e `mfa/verificar` não gravam o cookie e devolvem o token no campo `token`.
   - O campo só aparece nesse caso.
4. **Credencial ambígua.**
   - Cookie e Bearer no mesmo pedido: 400 `credencial-ambigua`, em qualquer rota autenticada.
   - O código está documentado nas rotas de sessão de `/auth`.
5. **Origem.**
   - A conferência de `Origin` (P5) continua como está.
   - O Bearer não é enviado sozinho pelo navegador, então não há CSRF a evitar com ele. Se um pedido com Bearer trouxer `Origin`, o `Origin` é conferido.
6. **MFA continua obrigatório.** O app verifica o código; a configuração do MFA também funciona com o Bearer, mas o app orienta fazê-la pelo site.
7. **Duração da sessão.**
   - Fica igual à do navegador (60 min sem uso, 12 h no máximo).
   - Uma duração própria para o app exige uma coluna nova em `sessao_usuario` e fica para uma decisão futura (A1b).

## Adendo de 2026-12-26: celular na conta (F08-08f, [#256](https://github.com/eduardozim/Senpai-MS/issues/256))

- **Rotas só do app:** `PUT` e `DELETE /api/v1/me/cameras/{camera_id}` exigem o modo móvel ligado e o cabeçalho do cliente; fora disso, 403 `so-no-app`. A lista (`GET`) é lida pelo navegador.
- **A renovação do anúncio conta como uso da sessão (P3):** com a câmera ligada, a sessão do app não cai por 60 min sem uso. O limite de 12 h continua. Encerrar ou revogar a sessão tira a câmera da lista.
- **Token do app roubado:** permitiria anunciar uma câmera falsa na conta da pessoa. Ela só entra numa luta se a pessoa a escolher, e a sessão pode ser revogada em Conta.
- **Ambiente local:** o Compose passa a repassar `SENPAI_API_CLIENTE_MOBILE` à API. O `ligar.sh --celular` a liga só naquela execução; sem a opção, o app fica desligado mesmo com a variável no `.env`.

## Adendo de 2026-12-26: a API pelo Wi-Fi, com HTTPS (F08-08i, [#262](https://github.com/eduardozim/Senpai-MS/issues/262))

O app deixa de depender do cabo e do `adb reverse`. Decisões WF1 a WF5, aprovadas pelo responsável em 2026-12-26.

- **Certificado próprio (WF1 e WF5).** Criado na primeira vez, só para este computador, com validade de 5 anos, em `%LOCALAPPDATA%\SenpAI\celular`, fora do repositório. A pessoa confere no app, uma vez, um código de 16 dígitos (o começo do SHA-256 do certificado). O app guarda o SHA-256 inteiro e recusa qualquer outro certificado.
- **Só as rotas do app (WF2).** Um nginx em HTTPS na porta 8443 (`infrastructure/docker/celular/celular.conf`) encaminha uma lista fechada de métodos e caminhos, e só com o cabeçalho do cliente. O resto responde 404, inclusive administração, dojos, lutas e a lista de câmeras, que é do navegador. Um teste confere a lista com o `openapi.json`.
- **Aberta só com `ligar.sh --celular`.** Ligar sem a opção, ou desligar, fecha a porta. Ela abre em todas as redes do computador: com o Docker no WSL, um IP só não funciona.
- **Firewall (WF3):** o SenpAI não muda o firewall. Nesta máquina, não foi preciso liberar nada.
- **IP que muda (WF4):** o app usa o IP. O nome do computador não foi encontrado pelo celular. Se o IP mudar, a pessoa digita o novo; o código continua o mesmo.
- **Sem log de acesso nessa porta,** que levaria o IP e os identificadores do caminho.
- **Riscos aceitos:** com a porta aberta, qualquer aparelho no Wi-Fi pode tentar entrar na conta; valem a senha, o MFA e os limites de tentativas. Para a API, todos os celulares chegam pelo mesmo IP: muitas senhas erradas num aparelho podem bloquear os outros por um tempo. O vídeo continua sem criptografia (ADR 0016).

## Consequências

- O token do app fica no Keystore do Android (`flutter_secure_storage`); o banco continua guardando só o SHA-256.
- Os logs já não registram cabeçalhos, então o `Authorization` não aparece.
- O `openapi.json` ganha o campo opcional `token` em `EtapaLogin`, `CodigosRecuperacao` e `SessaoAberta`. O site não usa o campo.
- O kendoca entra de novo, com senha e código, sempre que a sessão expira (A1b pode mudar isso).
- **Rollback:** `SENPAI_API_CLIENTE_MOBILE=0` desliga na hora; o código pode ser revertido sem migração.
