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
.venv/bin/python -c 'import openpesados.historico'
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
Description=Coletar anúncios do OpenPesados
StartLimitIntervalSec=1h
StartLimitBurst=3

[Service]
Type=oneshot
WorkingDirectory=$raiz
ExecStart="$raiz/.venv/bin/python" -m openpesados.historico coletar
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
OnCalendar=*-*-* 09:00:00 America/Sao_Paulo
Persistent=true
AccuracySec=1min

[Install]
WantedBy=timers.target
UNIT
systemd-analyze --user verify "$destino/$nome.service" "$destino/$nome.timer"
systemctl --user daemon-reload
systemctl --user enable --now "$nome.timer"
systemctl --user list-timers "$nome.timer"
