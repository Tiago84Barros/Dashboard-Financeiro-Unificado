#!/usr/bin/env bash
# Cópia dos três bancos para /srv/dfu/dumps/backup, guardando as 3 mais novas.
# O destino é o mesmo disco: protege de erro, não da perda do servidor. A cópia
# para o PC é o que protege disso.
set -euo pipefail
# papeis.sql leva a senha cifrada dos papéis: só root lê dentro da pasta.

raiz=/srv/dfu/dumps/backup
dia=$(date +%F)
docker exec dfu_warehouse sh -c \
  "mkdir -p /dumps/backup && rm -rf '/dumps/backup/$dia.parcial' && mkdir -m 700 '/dumps/backup/$dia.parcial'"
docker exec dfu_warehouse sh -c \
  "pg_dumpall -U postgres --roles-only > /dumps/backup/$dia.parcial/papeis.sql"
for banco in postgres noticias macro_staging; do
  docker exec dfu_warehouse \
    pg_dump -U postgres -Fc -f "/dumps/backup/$dia.parcial/$banco.dump" "$banco"
done
# Só vira cópia válida depois que os três terminaram.
docker exec dfu_warehouse sh -c \
  "rm -rf '/dumps/backup/$dia' && mv '/dumps/backup/$dia.parcial' '/dumps/backup/$dia'"
ls -1d "$raiz"/????-??-?? | sort -r | tail -n +4 | while read -r antiga; do
  docker exec dfu_warehouse rm -rf "/dumps/backup/$(basename "$antiga")"
done
