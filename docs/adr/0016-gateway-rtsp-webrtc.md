# ADR 0016: gateway RTSP para WebRTC, sem pose no servidor

- **Situação:** aceita (decisões G1 a G10 aprovadas pelo responsável em 2026-12-24); decisão 4 revista em 2026-12-25 ([#244](https://github.com/eduardozim/Senpai-MS/issues/244); veja o adendo)
- **Data:** 2026-12-24
- **Decisão de:** responsável pelo produto.
- **Issue:** [#231](https://github.com/eduardozim/Senpai-MS/issues/231).
- **Complementa:** a decisão 4 do [ADR 0006](0006-inferencia-somente-no-navegador.md) ("RTSP e OBS: um gateway no servidor só repassa o vídeo ao navegador por WebRTC, sem processar pose"). Nada do ADR 0006 é revogado.
- **Revê:** a II7 do [plano da F08](../F08-streaming-multicamera.md). O smartphone entra pelo app SenpAI Mobile, por RTSP, e não mais por uma página aberta no navegador do celular.

## Contexto

- **PRD:** prevê smartphones e câmeras IP/RTSP "como fontes (não como clientes completos)". Também diz: "Para RTSP/OBS, validar gateways e conectividade; navegador não consome RTSP diretamente."
- **ADR 0006:** a pose roda só no navegador. O servidor não roda o modelo.
- **App SenpAI Mobile:** já tem a "SenpAI Camera", uma tela nativa Android que serve H.264 de 1280×720 a 30 fps por RTSP (`rtsp://<IP>:8554/live`). Li o código do app sem alterá-lo e observei:
  - o RTSP não tem autenticação;
  - o app envia áudio AAC;
  - o SDP traz `a=rtrmap` onde o padrão é `a=rtpmap`.
- **Alternativas comparadas em 2026-12-24:**
  - página da fonte no navegador do celular, com QR e credencial própria;
  - pose no app nativo;
  - pose no servidor;
  - gateway que só repassa o vídeo.

  O responsável escolheu o gateway.
- **MediaMTX**, conferido em 2026-12-24 no repositório e na documentação oficial:
  - licença MIT; versão 1.23.0, de 21/12/2026; imagem `bluenviron/mediamtx`;
  - puxa uma fonte RTSP por caminho (`source`, `sourceOnDemand`);
  - entrega WebRTC por WHEP (`/<caminho>/whep`, HTTP 8889, mídia em UDP 8189);
  - autenticação por HTTP: a cada pedido, envia `user`, `password`, `token`, `ip`, `action`, `path` e `protocol`, e aceita só resposta 2xx;
  - API de controle, por padrão só em localhost.
- **Restrições do WebRTC no navegador:** o navegador recebe H.264 sem quadros B e áudio só em Opus ou G.711. AAC não passa.

## Decisões

1. **Escopo (G1).** O gateway roda só na rede local: na máquina de desenvolvimento ou num computador do dojo. Ele **puxa** o vídeo do celular, que está na mesma rede.
   - Um gateway na nuvem pede proposta própria.
   - O celular **enviando** o vídeo (modo cliente RTSP, SRT ou WHIP) também pede proposta própria.
2. **Componente (G2).** MediaMTX 1.23.0, licença MIT.
   - A imagem fica fixada por digest, sem a variante `-ffmpeg`.
   - Serviço `gateway` no Compose, num perfil próprio (`stream`), ligado só quando pedido (`ligar.sh --gateway`).
3. **Função única (G3).** O gateway só repassa RTSP para WebRTC.
   - Sem gravação, HLS, RTMP, SRT nem publicação.
   - Sem conversão de formato e sem pose.
   - A gravação do vídeo continua no navegador, pelo `MediaRecorder`, seguindo a escolha e a declaração sobre terceiros da luta ao vivo.
4. **Cadastro da fonte (G4).** O titular informa `rtsp://usuario:senha@IP:porta/caminho` na luta ao vivo. O backend aceita só:
   - o esquema `rtsp`;
   - um IPv4 privado, fora de loopback e da rede do Compose;
   - um endereço sem nome de host, o que evita o redirecionamento por DNS;
   - usuário e senha preenchidos.

   A fonte conta no limite de 4 transmissões por sessão. **O endereço e a senha não vão para o banco nem para os logs.** Eles só existem no caminho do gateway, chamado pelo ID da transmissão. O caminho é apagado no fim, no cancelamento, na expiração (2 h) e na partida do sistema.
5. **Quem assiste (G5).** O backend entrega ao navegador um token de leitura daquela transmissão, de vida curta, e guarda só o hash dele. O MediaMTX consulta o backend a cada pedido.
   - **Passa só a combinação:**
     - `action=read`;
     - `protocol=webrtc`;
     - o caminho daquela transmissão;
     - transmissão ativa;
     - pessoa ainda com permissão no dojo.
   - **Todo o resto é recusado,** inclusive publicar.
   - O gancho fica numa rota interna, acessível só pela rede do Compose. Ele exige um segredo compartilhado, `SENPAI_GATEWAY_SEGREDO`, vindo do ambiente. O nginx não encaminha essa rota.
6. **API de controle (G6).** Fica só na rede do Compose e é autenticada pelo mesmo gancho, com o segredo.
7. **Rede (G7).**
   - WHEP (8889/TCP) e mídia (8189/UDP) ficam abertos na máquina.
   - `webrtcAdditionalHosts` recebe o IP da rede local, vindo do ambiente do processo (`SENPAI_GATEWAY_IP`).
   - O RTSP é puxado por TCP.
   - O WHEP é aceito só das origens do SenpAI.
8. **No navegador (G8).** O WHEP usa `RTCPeerConnection`, sem dependência nova.
   - O vídeo entra no mesmo `capturar`, no mesmo motor e na mesma gravação das câmeras locais. O áudio é ignorado.
   - O instante de cada quadro é o da chegada ao navegador. O atraso da rede não é compensado sozinho: a fusão usa o deslocamento por vídeo com correção humana (F08-04a), e o atraso é medido na F08-08d.
9. **Coordenação com o SenpAI Mobile (G9).** O app é de outra trilha, num repositório próprio. A trilha Mobile faz no app:
   - **M1:** autenticação no RTSP, com usuário e senha gerados a cada transmissão;
   - **M2:** modo só vídeo, sem pedir o microfone;
   - **M3:** correção do `a=rtrmap` do SDP, se o teste confirmar o problema;
   - **M4:** H.264 sem quadros B;
   - **M5:** endereço completo para copiar.

   Sem a M1, o vídeo do celular fica aberto a qualquer aparelho do Wi-Fi. A tela do SenpAI avisa disso.
10. **Testes (G10).**
    - pytest da validação do endereço, do gancho, do token, da limpeza e do cliente da API de controle contra um servidor falso.
    - Vitest do WHEP, com um `RTCPeerConnection` falso.
    - E2E local com o MediaMTX e uma fonte RTSP de teste gerada pelo `ffmpeg`. No CI, esse E2E fica pulado sem o gateway.
    - Medição com um celular real (F08-08d): atraso, fps, quadros perdidos e reconexão, sem meta.

## Adendo de 2026-12-25: câmera sem usuário e senha (F08-08e, [#244](https://github.com/eduardozim/Senpai-MS/issues/244))

Muda só a decisão 4 (G4), pelas decisões P5 a P8 da [proposta de conexão das câmeras](../F08-proposta-celular-na-conta.md), aprovadas pelo responsável em 2026-12-25.

- **Usuário e senha passam a ser opcionais:** os dois ou nenhum. Só um dos dois continua recusado. Há câmera IP que não tem usuário e senha.
- **Na tela, basta deixar os dois campos em branco** (revista em 2026-12-25, a pedido do responsável: antes, só com uma caixa marcada). Um texto fixo avisa que uma câmera sem senha pode ser vista por qualquer pessoa na mesma rede. **A M1 (G9) também foi revista no mesmo dia, a pedido do responsável:** o app SenpAI Camera passa a transmitir sem usuário e senha, porque digitá-los a cada transmissão não servia para o uso. Risco aceito: enquanto transmite, a câmera pode ser vista por qualquer aparelho no mesmo Wi-Fi. Publicar continua restrito ao próprio celular.
- **O caminho aceita `?` e parâmetros,** que muitas câmeras IP usam para escolher o canal.
- **Não muda:** só IPv4 nas redes permitidas, nada no banco nem nos logs, até 4 fontes por sessão e só o titular da luta. As câmeras não ficam guardadas para a próxima luta.
- **Risco aceito:** o SenpAI não confirma que o dono da câmera autorizou o uso. Numa câmera sem senha, também não há essa barreira na própria câmera.

## Adendo de 2026-12-26: celular na conta (F08-08f, [#256](https://github.com/eduardozim/Senpai-MS/issues/256))

Complementa a decisão 4 (G4) para o celular da própria pessoa, pelas decisões P1 a P4 da [proposta de conexão das câmeras](../F08-proposta-celular-na-conta.md) e CC1 a CC4.

- **O endereço vem do app, e não do navegador.** O app informa IP e porta, que passam pela mesma validação: IPv4 nas redes permitidas. O caminho é sempre `/live`, sem usuário e senha.
- **Continua fora do banco, dos logs e das respostas.** Fica só na memória da API, por até 45 s sem renovação; a transmissão que usa a câmera guarda o último endereço enquanto durar.
- **O endereço pode mudar durante a luta,** se o celular voltar de uma queda com outro IP. A troca é feita no mesmo caminho do gateway, só com um anúncio novo da mesma conta e da mesma câmera.
- **Limitação:** vale para um só processo da API, como é hoje.

## Alternativas descartadas

- **Pose no servidor:** revogaria as decisões 1 e 2 do ADR 0006. Traria inferência em CPU no servidor, dependências novas, fila, custo na nuvem e mais um motor para manter. O vídeo do celular iria ao servidor para ser processado.
- **Página da fonte no navegador do celular**, com QR e credencial própria: dispensa o gateway, mas não usa o app SenpAI Mobile. Exige HTTPS local e confiar numa CA no celular. Pode voltar numa proposta própria, inclusive para o iPhone.
- **Pose no app nativo:** mudaria o ADR 0006 e exigiria reescrever o pré e o pós-processamento em Dart, com testes de paridade. Seria um segundo motor.
- **Gateway na nuvem:** o celular fica atrás de NAT. Exigiria o envio pelo celular e um serviço publicado. Fica para proposta própria.

## Consequências

- **Fontes cobertas:** o smartphone, pelo app Android, e câmeras IP com RTSP na rede local entram pelo mesmo caminho. O AC-02 ("RTSP [...] e smartphone testados conforme matriz de fontes") passa a ser coberto por este caminho. Os documentos do kit não são editados.
- **iPhone:** fica de fora, porque o app é só Android.
- **Privacidade:** o vídeo passa pelo gateway na rede local, sem ser gravado nem processado ali. A gravação e a declaração sobre terceiros seguem as regras da luta ao vivo. O endereço e a senha do celular não ficam guardados.
- **Sincronia:** o atraso entre o celular e o navegador ainda não foi medido. Até a medição, a fusão depende do deslocamento corrigido pela pessoa.
- **Infraestrutura:** um serviço novo no Compose, opcional e só local. Nada muda no ambiente publicado.
- **Licença:** MIT, compatível com uso comercial. O aviso de licença vai junto da imagem.
- **Pendente de conferência na F08-08b:** as rotas da API de controle para criar e apagar caminhos. Se não existirem como esperado, a alternativa é um caminho por padrão, com a fonte resolvida pelo gancho. Pendente também a rede do Docker Desktop no Windows para o UDP do WebRTC.

## Rollback

- Esta decisão: reverter o PR do ADR.
- O serviço da F08-08b é opcional: desligar o perfil `stream` volta o sistema ao estado anterior. Cada entrega tem seu próprio rollback.
