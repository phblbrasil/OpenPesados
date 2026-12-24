#!/bin/sh
# Complementa as coletas da nuvem usando a mesma fila do Supabase.
set -eu
umask 077
raiz=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
cd "$raiz"
case "$raiz" in *[%\"\\\$]*) echo "Caminho incompatível com o systemd" >&2;exit 1;; esac
destino="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$destino"
export PYTHONPATH="$raiz/.local/leiloes/sodre"
.venv/bin/python -c 'import openpesados.expansao, playwright.sync_api, pypdf, dotenv'
for rotina in diaria leiloes; do
    nome=openpesados-29-$rotina
    for tipo in service timer; do
        unidade="$destino/$nome.$tipo"
        if [ -e "$unidade" ] && ! grep -Fxq "# OpenPesados $raiz" "$unidade"; then
            echo "Unidade de outra instalação em $unidade" >&2
            exit 1
        fi
    done
    case "$rotina" in
        diaria) horario="14:35:00";;
        leiloes) horario="*:53:00";;
    esac
    cat > "$destino/$nome.service" <<UNIT
# OpenPesados $raiz
[Unit]
Description=OpenPesados 29 - $rotina
[Service]
Type=oneshot
WorkingDirectory=$raiz
Environment="PYTHONPATH=$PYTHONPATH"
ExecStart="$raiz/.venv/bin/python" -m openpesados.expansao $rotina
TimeoutStartSec=45min
UMask=0077
UNIT
    cat > "$destino/$nome.timer" <<UNIT
# OpenPesados $raiz
[Unit]
Description=OpenPesados 29 - reserva $rotina
[Timer]
OnCalendar=*-*-* $horario America/Sao_Paulo
Persistent=true
[Install]
WantedBy=timers.target
UNIT
    systemd-analyze --user verify "$destino/$nome.service" "$destino/$nome.timer"
    systemctl --user daemon-reload
    systemctl --user enable "$nome.timer"
    systemctl --user restart "$nome.timer"
done
