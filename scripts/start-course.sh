#!/usr/bin/env bash
set -euo pipefail
project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root"
emulators=false
port=8000
skip_build=false
while [[ $# -gt 0 ]]; do
  case "$1" in
    --emulators) emulators=true; shift ;;
    --skip-build) skip_build=true; shift ;;
    --port) port="${2:?Falta puerto}"; shift 2 ;;
    *) echo "Opción desconocida: $1" >&2; exit 2 ;;
  esac
done
[[ "$port" =~ ^[0-9]+$ ]] && (( port >= 1024 && port <= 65535 )) || { echo 'Puerto inválido' >&2; exit 2; }
command -v java >/dev/null
command -v node >/dev/null
if [[ "$skip_build" == false ]]; then command -v mvn >/dev/null; mvn -B -ntp -f spring/pom.xml verify; fi
if [[ ! -x web/.venv/bin/python ]]; then python3 -m venv web/.venv; fi
web/.venv/bin/python -m pip install -r web/requirements.txt
(cd web && if [[ ! -d node_modules/firebase ]]; then npm ci --no-audit --no-fund; fi; npm run build)
if [[ "$emulators" == true ]]; then
  printf -v command 'node %q --port %q --emulators' "$project_root/scripts/course-runtime.mjs" "$port"
  cd web
  exec node node_modules/firebase-tools/lib/bin/firebase.js emulators:exec --config firebase.test.json --project demo-dispensalud-web --only auth,firestore "$command"
else
  exec node scripts/course-runtime.mjs --port "$port"
fi
