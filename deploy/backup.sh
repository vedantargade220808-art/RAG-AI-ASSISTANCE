#!/bin/sh
# Keep Chroma's SQLite and HNSW data together with the lecture ledger.
set -eu
umask 077

state_dir=/var/lib/vedantix
backup_dir=/var/backups/vedantix
mkdir -p "$backup_dir"
chmod 700 "$backup_dir"

exec 9>/run/lock/vedantix-backup.lock
flock -n 9
test -f "$state_dir/vector_db/chroma.sqlite3"
test -f "$state_dir/library.sqlite3"

archive="$backup_dir/vedantix-$(date -u +%Y%m%dT%H%M%SZ).tar.gz"
temporary=$(mktemp "$backup_dir/.vedantix-XXXXXX")
restart=false
cleanup() {
    rm -f "$temporary"
    if [ "$restart" = true ]; then
        systemctl start vedantix.service
    fi
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

# Application, ingestion and import jobs must not write the index during backup.
if systemctl is-active --quiet vedantix.service; then
    restart=true
    systemctl stop vedantix.service
fi

tar -C "$state_dir" -czf "$temporary" .
tar -tzf "$temporary" >/dev/null
mv "$temporary" "$archive"
# Retain at most two weeks of daily application snapshots on this disk.
find "$backup_dir" -maxdepth 1 -type f -name 'vedantix-*.tar.gz' -mtime +14 -delete
printf 'Vedantix backup saved to %s\n' "$archive"
