#!/usr/bin/env bash
# Copies the database from Supabase to the server's PostgreSQL. Run as root by
# .github/workflows/server.yml (input copy_data); the Supabase address comes on stdin,
# so it never appears in a command line or a log:
#   printf '%s\n' "$SUPABASE_DB_URL" | bash /opt/uzei/current/deploy/copy_db.sh
#
# The copy goes into a new database first; only when every table has the same number of
# rows as in Supabase does it replace the server's "uzei" database (the old one is kept
# as uzei_prev until the next copy). Supabase itself is only read.
set -euo pipefail
if [ -f /etc/uzei/cutover ]; then      # deploy/cutover.sh: the bot and the pipeline write here now
  echo "::notice::Nothing copied from Supabase: the bot already works with this server's database, and the copy would overwrite newer data."
  exit 0
fi
IFS= read -r SRC
[ -n "$SRC" ] || { echo "::error::no Supabase address on stdin"; exit 1; }
SRC=${SRC/:6543\//:5432\/}       # pg_dump needs the session pooler, not the transaction one

psql_src() { psql "$SRC" -X -tA -v ON_ERROR_STOP=1 -c "$1"; }
psql_new() { sudo -u uzei psql -X -tA -d uzei_new -c "$1"; }

echo "== source"
# tables and views (the app reads the "posts" view), compared by row count after the copy
TABLES=$(psql_src "select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
                   where n.nspname = 'public' and c.relkind in ('r', 'p', 'v') order by 1")
[ -n "$TABLES" ] || { echo "::error::Supabase has no tables in the public schema"; exit 1; }
[[ $'\n'"$TABLES"$'\n' == *$'\n'posts$'\n'* ]] || { echo "::error::Supabase has no posts view"; exit 1; }

echo "== dump and load"
sudo -u postgres dropdb --if-exists uzei_new
sudo -u postgres createdb -O uzei uzei_new
pg_dump "$SRC" --schema=public --no-owner --no-privileges --no-publications --no-subscriptions \
  | sudo -u uzei psql -X -q -d uzei_new -v ON_ERROR_STOP=0 2> /tmp/uzei_copy_errors.log || true
ERRORS=$(grep -c 'ERROR' /tmp/uzei_copy_errors.log || true)
# only the ERROR line, never the DETAIL line after it (that one can quote row values)
FIRST_ERROR=$(grep -m 1 'ERROR' /tmp/uzei_copy_errors.log | cut -c1-200 || true)

echo "== compare"
BAD=""
SUMMARY=""
for t in $TABLES; do
  a=$(psql_src "select count(*) from public.\"$t\"")
  b=$(psql_new "select count(*) from public.\"$t\"" 2>/dev/null || echo missing)
  SUMMARY="$SUMMARY $t=$b"
  [ "$a" = "$b" ] || BAD="$BAD $t($a/$b)"
done
if [ -n "$BAD" ]; then
  head -n 20 /tmp/uzei_copy_errors.log || true
  echo "::error::copy differs from Supabase (source/copy):$BAD; the server's database was not replaced"
  exit 1
fi

echo "== switch"
systemctl stop uzei-app
sudo -u postgres dropdb --if-exists uzei_prev
if [ "$(sudo -u postgres psql -tAc "select 1 from pg_database where datname = 'uzei'")" = 1 ]; then
  sudo -u postgres psql -q -c 'alter database uzei rename to uzei_prev'
fi
sudo -u postgres psql -q -c 'alter database uzei_new rename to uzei'
systemctl start uzei-app
echo "::notice::Database copied from Supabase (rows:$SUMMARY; load warnings: $ERRORS${FIRST_ERROR:+, first: $FIRST_ERROR})"
