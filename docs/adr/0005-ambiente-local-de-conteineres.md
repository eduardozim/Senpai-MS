# ADR 0005: ambiente local de contêineres e Kubernetes

- **Situação:** aceita; a decisão 5 (GPU) foi substituída pelo [ADR 0006](0006-inferencia-somente-no-navegador.md)
- **Data:** 2026-12-10
- **Decisão de:** responsável pelo produto.
- **Issue:** #6.

## Contexto

O prompt da F02 pede:
- validar desde o início o Windows com WSL2, o `nvidia-smi`, o CUDA em contêiner e o Kubernetes local;
- Docker Compose com os perfis Core, AI e Full;
- não subir todos os serviços sem necessidade comprovada.

Situação da máquina de desenvolvimento ([ADR 0002](0002-capacidade-de-hardware.md)):
- Windows 11 Home, que não tem Hyper-V;
- RTX 4050 Laptop com 6 GB de VRAM;
- 32 GB de RAM;
- disco C: com pouco espaço livre e D: com mais folga.

O Norton instalado na máquina inspeciona o tráfego HTTPS dos programas do Windows.

## Decisões

### 1. Ferramentas

| Ferramenta | Versão validada | Observação |
| --- | --- | --- |
| WSL | 2.7.12 | padrão WSL2 |
| Ubuntu | 24.04, em `D:\WSL\Ubuntu-24.04` | distribuição de trabalho |
| Docker Desktop | 4.102.0 (motor 29.10.1), dados em `D:\Docker` | backend WSL2; runtime `nvidia` presente |
| Kubernetes | 1.36.1, modo kubeadm, 1 nó, do próprio Docker Desktop | contexto `docker-desktop` |

**Licença do Docker Desktop:** uso gratuito, porque o responsável confirmou que se enquadra nas condições da licença (uso pessoal ou empresa pequena). Se isso mudar, a licença precisa de nova decisão.

### 2. Uso pelo Ubuntu

`docker` e `kubectl` são usados **de dentro do Ubuntu**.

- **Motivo:** no Windows, o Norton intercepta até a conexão local com o Kubernetes (`127.0.0.1:6443`) e troca o certificado do cluster por um seu, então o `kubectl` do Windows falha com erro de certificado. Pelo Ubuntu, o tráfego não passa pelo Norton.
- **Sem atalhos inseguros:** não se cria exceção no antivírus e não se desliga a verificação de certificados.

### 3. Discos

Os discos virtuais do Ubuntu e do Docker ficam no D:. O C: guarda só os programas.

### 4. Escopo dos serviços

Os perfis do Compose sobem só serviços que já existem: o motor de IA e a leitura de vídeo.
- **Banco, armazenamento de objetos e fila:** entram quando a fase que os usa começar (F05/F06).
- **Perfil Core:** fica vazio até existir o backend.

### 5. GPU

A GPU de 6 GB atende **um uso de cada vez**, como já decidido no ADR 0002. No Kubernetes, o acesso à GPU passa pelo plugin de dispositivo da NVIDIA, a validar na etapa F02-04. Se não funcionar, o bloqueio fica registrado, como o gate da F02 permite.

## Consequências

- **Comandos:** a documentação usa os comandos a partir do Ubuntu ([SETUP.md](../SETUP.md), seção 5).
- **Versões:** ficam registradas, porque atualizações do Docker Desktop podem mudar menus e comportamento.
- **Rollback do ambiente:** desinstalar o Docker Desktop e remover a distribuição com `wsl --unregister Ubuntu-24.04`. Nenhum dado do projeto fica dentro deles.
