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
case ${1-} in
    --all)
        # ASPIRE is in both lists. Fetch the registered version first.
        bash download.sh --discovery
        bash download.sh
        fetch benchmark-mimicgen.pdf "https://proceedings.mlr.press/v229/mandlekar23a/mandlekar23a.pdf"
        fetch benchmark-robomimic.pdf "https://arxiv.org/pdf/2108.03298"
        echo "Verified 21 reference PDFs. Run python3 scripts/sync_docs.py from the project root."
        exit 0
        ;;
    --discovery|--check-discovery|"") ;;
    *) echo "Usage: bash references/download.sh [--all|--discovery|--check-discovery]" >&2; exit 2 ;;
esac
if [[ ${1-} == --discovery || ${1-} == --check-discovery ]]; then
    command -v sha256sum >/dev/null
    count=0
    while read -r hash file version; do
        [[ $hash =~ ^[0-9a-f]{64}$ && $file =~ ^[0-9a-z-]+\.pdf$ ]]
        [[ $version =~ ^[0-9]{4}\.[0-9]{5}v[1-9][0-9]*$ ]]
        if [[ $1 == --discovery && ! -e $file ]]; then
            fetch "$file" "https://arxiv.org/pdf/$version"
        fi
        printf '%s  %s\n' "$hash" "$file" | sha256sum -c -
        pdfinfo "$file" >/dev/null
        count=$((count + 1))
    done < discovery-pdfs.txt
    [[ $count == 9 ]]
    exit 0
fi
pids=()
while read -r file url; do
    fetch "$file" "$url" &
    pids+=("$!")
done < <(awk '/^\| [0-9][0-9]-/ {print $2, $(NF-1)}' README.md)
[[ ${#pids[@]} == 11 ]] || exit 1
status=0
for pid in "${pids[@]}"; do wait "$pid" || status=1; done
exit "$status"
