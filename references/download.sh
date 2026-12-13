#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
command -v pdfinfo >/dev/null
command -v curl >/dev/null
fetch() {
    local file=$1 url=$2
    if pdfinfo "$file" >/dev/null 2>&1; then return 0; fi
    if curl -fsSL --connect-timeout 15 --max-time 180 "$url" -o "$file.part" &&
       pdfinfo "$file.part" >/dev/null && mv "$file.part" "$file"; then
        echo "Saved $file"
    else
        rm -f "$file.part"
        echo "Failed $file ($url)" >&2
        return 1
    fi
}
pids=()
while read -r file url; do
    fetch "$file" "$url" &
    pids+=("$!")
done < <(awk '/^\| [0-9][0-9]-/ {print $2, $(NF-1)}' README.md)
[[ ${#pids[@]} == 11 ]] || exit 1
status=0
for pid in "${pids[@]}"; do wait "$pid" || status=1; done
exit "$status"
