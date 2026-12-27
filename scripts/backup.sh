#!/bin/sh
# Cadangan database (format custom pg_dump) + berkas unggahan.
#   sh scripts/backup.sh          satu kali sekarang
#   sh scripts/backup.sh loop     setiap hari pada BACKUP_HOUR_UTC (dipakai layanan `backup` di docker-compose.prod.yml)
# Koneksi lewat variabel standar PostgreSQL: PGHOST, PGPORT, PGUSER, PGPASSWORD, PGDATABASE.
# Memulihkan: lihat docs/deployment_guide.md bagian "Cadangan dan pemulihan".
set -eu
DIR="${BACKUP_DIR:-./backups}"
KEEP="${BACKUP_KEEP_DAYS:-14}"

once() {
  mkdir -p "$DIR"
  stamp=$(date -u +%Y%m%d_%H%M%S)
  # ditulis ke berkas sementara dulu: cadangan yang gagal di tengah jalan tidak pernah tampak sebagai cadangan yang sah
  pg_dump --format=custom --no-owner --file="$DIR/.db.tmp"
  pg_restore --list "$DIR/.db.tmp" > /dev/null
  mv "$DIR/.db.tmp" "$DIR/rcip_db_$stamp.dump"
  for d in ${FILES_DIRS:-}; do
    [ -d "$d" ] || continue
    name=$(basename "$d")
    tar -czf "$DIR/.files.tmp" -C "$(dirname "$d")" "$name"
    mv "$DIR/.files.tmp" "$DIR/rcip_${name}_$stamp.tar.gz"
  done
  # yang lama baru dihapus setelah cadangan hari ini berhasil
  find "$DIR" -maxdepth 1 -name 'rcip_*' -mtime "+$KEEP" -exec rm -f {} +
  echo "Cadangan selesai: $DIR/rcip_db_$stamp.dump"
}

if [ "${1:-}" != "loop" ]; then once; exit 0; fi

last=""
while true; do
  if [ "$(date -u +%H)" = "${BACKUP_HOUR_UTC:-19}" ] && [ "$last" != "$(date -u +%F)" ]; then
    # dijalankan sebagai proses sendiri: di dalam `if`, `set -e` tidak berlaku sehingga kegagalan pg_dump bisa lolos
    if sh "$0"; then last=$(date -u +%F); else echo "Cadangan GAGAL; dicoba lagi dalam 5 menit" >&2; fi
  fi
  sleep 300
done
