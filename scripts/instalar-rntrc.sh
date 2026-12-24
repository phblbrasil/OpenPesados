#!/bin/sh
# Atualizar o cruzamento em horário independente da importação do RENAVAM.
set -eu
umask 077
raiz=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
cd "$raiz"
case "$raiz" in *[%\"\\\$]*) echo "Caminho incompatível com a unidade do systemd" >&2;exit 1;; esac
.venv/bin/python -c "import openpesados.rntrc_vw30"
destino="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$destino"
nome=openpesados-rntrc
for tipo in service timer; do
    unidade="$destino/$nome.$tipo"
    if [ -e "$unidade" ] && ! grep -Fxq "# OpenPesados $raiz" "$unidade"; then
        echo "Já existe uma unidade de outra instalação" >&2
        exit 1
    fi
done
cat > "$destino/$nome.service" <<UNIT
# OpenPesados $raiz
[Unit]
Description=Cruzar transportadores e a frota municipal do VW 30.320

[Service]
Type=oneshot
WorkingDirectory=$raiz
ExecStart="$raiz/.venv/bin/python" -m openpesados.rntrc_vw30
TimeoutStartSec=45min
UMask=0077
NoNewPrivileges=yes
UNIT
cat > "$destino/$nome.timer" <<UNIT
# OpenPesados $raiz
[Unit]
Description=Atualizar RNTRC e RENAVAM no OpenPesados

[Timer]
OnCalendar=*-*-* 12:35:00 America/Sao_Paulo
Persistent=true

[Install]
WantedBy=timers.target
UNIT
systemd-analyze --user verify "$destino/$nome.service" "$destino/$nome.timer"
systemctl --user daemon-reload
systemctl --user enable "$nome.timer"
systemctl --user restart "$nome.timer"
systemctl --user list-timers "$nome.timer"
