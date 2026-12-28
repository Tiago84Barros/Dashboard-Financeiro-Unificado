#!/usr/bin/env bash
# No PC, o app pega o código novo quando o dono entra na sessão. O servidor
# nunca reinicia, então esta rotina diária faz o papel. Roda como root só para
# poder reiniciar o serviço; git e pip rodam como dfu.
set -euo pipefail

como_dfu() { runuser -u dfu -- "$@"; }

como_dfu git -C /srv/dfu/rotinas fetch --quiet origin main
como_dfu git -C /srv/dfu/rotinas checkout --quiet --detach origin/main
como_dfu /srv/dfu/venv/bin/pip install --quiet \
  -r /srv/dfu/rotinas/requirements.txt -r /srv/dfu/rotinas/requirements-web.txt
systemctl restart dfu-app4-web.service
