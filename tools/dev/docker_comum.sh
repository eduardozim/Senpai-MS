# Funções do ligar.sh e do desligar.sh para o Docker Desktop (#328). Não rode direto: os dois scripts carregam este.
# Usam RAIZ_WIN, DISTRO e PYTHON, definidos por quem carrega.

TENTATIVA=20

# O `docker info` responde mesmo com o Docker travado: por isso, lista também os contêineres. O prazo de dentro é
# menor que o de fora, para não deixar o comando preso no Ubuntu.
docker_responde() {
  MSYS_NO_PATHCONV=1 timeout --foreground -k 5 "$TENTATIVA" wsl.exe -d "$DISTRO" --cd "$RAIZ_WIN" -- \
    timeout -k 1 "$((TENTATIVA - 3))" sh -c "docker info && docker ps" >/dev/null 2>&1
}

como_destravar() {
  cat >&2 <<'FIM'
O Docker Desktop parece travado. Para destravar e ligar o sistema, rode no Git Bash:
  tools/dev/ligar.sh --destravar          (acrescente as opções de sempre, como --analise)
Ele fecha o Docker e tudo o que estiver aberto no WSL: salve antes.

Se preferir fazer à mão:
  1. encerre o "Docker Desktop" no Gerenciador de Tarefas;
  2. no PowerShell, rode: wsl --shutdown
  3. abra o Docker Desktop, espere 2 minutos e rode tools/dev/ligar.sh.
Os dados do sistema ficam no volume do banco. Não use "Reset" nem "Clean / Purge data": eles apagam os dados.
FIM
}

# Para os bancos PostgreSQL por dentro da máquina do Docker, que atende mesmo com o Docker travado. Sem resposta, segue:
# o PostgreSQL se recupera sozinho na próxima partida.
parar_bancos() {
  MSYS_NO_PATHCONV=1 timeout --foreground -k 5 45 wsl.exe -d docker-desktop -u root -- sh >/dev/null 2>&1 <<'FIM'
principais() {
  for p in /proc/[0-9]*; do
    [ "$(cat "$p/comm" 2>/dev/null)" = postgres ] || continue
    pai=$(awk '/^PPid:/ { print $2 }' "$p/status" 2>/dev/null)
    [ "$(cat "/proc/$pai/comm" 2>/dev/null)" = postgres ] || echo "${p#/proc/}"
  done
}
bancos=$(principais)
[ -n "$bancos" ] || exit 0
kill -INT $bancos
for _ in $(seq 1 30); do
  vivos=0
  for b in $bancos; do [ -d "/proc/$b" ] && vivos=1; done
  [ "$vivos" = 0 ] && exit 0
  sleep 1
done
exit 1
FIM
}
