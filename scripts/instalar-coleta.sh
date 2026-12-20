#!/bin/sh
# Instala a rotina para o usuário atual, sem sudo.
set -eu
umask 077
raiz=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
destino="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
nome=openpesados-coleta
cd "$raiz"
case "$raiz" in
  *[%\"\\\$]*) echo 'O caminho do projeto contém caracteres reservados do systemd.' >&2; exit 1 ;;
esac
case "${1:-local}" in
    local)
        .venv/bin/python -c 'import openpesados.historico'
        tarefa="openpesados.historico coletar"
        horario="09:00:00"
        ;;
    replica)
        .venv/bin/python -m openpesados.postgres sincronizar
        tarefa="openpesados.postgres sincronizar"
        horario="09:40:00"
        ;;
    *) echo "Uso: $0 [local|replica]" >&2; exit 1 ;;
esac
mkdir -p "$destino"
for tipo in service timer; do
    unidade="$destino/$nome.$tipo"
    if [ -e "$unidade" ] && ! grep -Fxq "# OpenPesados $raiz" "$unidade"; then
        echo "Já existe uma unidade de outra instalação em $unidade" >&2
        exit 1
    fi
done
cat > "$destino/$nome.service" <<UNIT
# OpenPesados $raiz
[Unit]
Description=Atualizar a base do OpenPesados
StartLimitIntervalSec=1h
StartLimitBurst=3

[Service]
Type=oneshot
WorkingDirectory=$raiz
ExecStart="$raiz/.venv/bin/python" -m $tarefa
UMask=0077
NoNewPrivileges=yes
TimeoutStartSec=20min
Restart=on-failure
RestartSec=15min
UNIT
cat > "$destino/$nome.timer" <<UNIT
# OpenPesados $raiz
[Unit]
Description=Atualizar diariamente a base local do OpenPesados

[Timer]
OnCalendar=*-*-* $horario America/Sao_Paulo
Persistent=true
AccuracySec=1min

[Install]
WantedBy=timers.target
UNIT
systemd-analyze --user verify "$destino/$nome.service" "$destino/$nome.timer"
systemctl --user daemon-reload
systemctl --user enable "$nome.timer"
systemctl --user restart "$nome.timer"
systemctl --user list-timers "$nome.timer"
