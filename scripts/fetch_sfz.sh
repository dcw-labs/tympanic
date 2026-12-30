#!/usr/bin/env bash
# Downloads 100% CC0 1.0 Universal SFZ acoustic instruments for Tympanic's optional SFZ renderer:
# - 7 FreePats acoustic SFZ banks (~30 MB)
# - Sparse orchestral subset of Versilian Studios VSCO-2 CE (SFZ branch, CC0 1.0)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$ROOT/assets/sfz"

REPOS=(
  spanish-classical-guitar
  button-accordion-HN
  ocarina1
  old-piano-FB
  ukulele1
  world-percussion
  electric-bass-YR
)

for r in "${REPOS[@]}"; do
  dest="$ROOT/assets/sfz/$r"
  if [ ! -d "$dest" ]; then
    echo "Fetching CC0 SFZ bank: freepats/$r ..."
    git clone --depth 1 "https://github.com/freepats/$r.git" "$dest"
    rm -rf "$dest/.git"
  else
    echo "Already present: assets/sfz/$r"
  fi
done

VSCO="$ROOT/assets/sfz/vsco2"
if [ ! -d "$VSCO" ]; then
  echo "Fetching CC0 SFZ bank (sparse): sgossner/VSCO-2-CE (SFZ branch) ..."
  git clone --depth 1 --filter=blob:none --sparse -b SFZ https://github.com/sgossner/VSCO-2-CE.git "$VSCO"
  (
    cd "$VSCO"
    git sparse-checkout set --no-cone \
      "/LICENSE" "/README.md" "/*.sfz" \
      "/Strings/Solo Violin/**" \
      "/Strings/Violin Section/**" \
      "/Strings/Viola Section/**" \
      "/Strings/Solo Contrabass/**" \
      "/Strings/Cello Section/**" \
      "/Strings/Harp/**" \
      "/Brass/Trumpet/**" \
      "/Brass/Tenor Trombone/**" \
      "/Brass/F Horn/**" \
      "/Brass/Tuba/**" \
      "/Woodwinds/Clarinet/**" \
      "/Woodwinds/Bassoon/**" \
      "/Woodwinds/Flute/**" \
      "/Woodwinds/Oboe/**" \
      "/Woodwinds/Piccolo/**" \
      "/Keys/Upright Nr1/**" \
      "/Keys/Organ/**" \
      "/Percussion/**"
  )
  rm -rf "$VSCO/.git"
else
  echo "Already present: assets/sfz/vsco2"
fi

echo "Done! All CC0 SFZ banks ready under assets/sfz/."
