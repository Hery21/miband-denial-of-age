#!/bin/bash
# Runs the app in the simulator, drives a trip through it and checks what it would send to the band.
set -euo pipefail
app=$1 out=$2 id=com.hery21.bandmaps
mkdir -p "$out"
phone=$(xcrun simctl list devices available -j | python3 -c '
import json, sys
print(next(d["udid"] for r, ds in json.load(sys.stdin)["devices"].items() if "iOS" in r for d in ds if d["name"].startswith("iPhone")))')
xcrun simctl bootstatus "$phone" -b >/dev/null
xcrun simctl install "$phone" "$app"
xcrun simctl privacy "$phone" grant location "$id"
xcrun simctl location "$phone" set 37.3349,-122.0090
xcrun simctl launch --console-pty "$phone" "$id" -demoTo 37.3230,-122.0322 >"$out/app.log" 2>&1 &

wait_for() {  # text, seconds
  for ((i = 0; i < $2; i++)); do grep -q "$1" "$out/app.log" && return; sleep 1; done
  echo "Timed out waiting for: $1"; return 1
}
wait_for '^PATH' 90
# Drive the exact route the app was given, about 25 m at a time, starting with the way to the road.
# (`simctl location start` accepts a route but never moved the phone here.)
grep -m1 '^PATH' "$out/app.log" | tr -d '\r' | python3 -c '
import math, sys
points = [(37.3349, -122.0090)] + [tuple(map(float, p.split(","))) for p in sys.stdin.read().split()[1:]]
for a, b in zip(points, points[1:]):
    metres = math.hypot(b[0] - a[0], (b[1] - a[1]) * math.cos(math.radians(a[0]))) * 111_195
    n = math.ceil(metres / 25)
    for i in range(1, n + 1):
        print(f"{a[0] + (b[0] - a[0]) * i / n:.6f},{a[1] + (b[1] - a[1]) * i / n:.6f}")
' >"$out/drive.txt"
while read -r place; do xcrun simctl location "$phone" set "$place" </dev/null >/dev/null; sleep 0.5; done <"$out/drive.txt" &
sleep 30
xcrun simctl io "$phone" screenshot "$out/driving.png"
# A small copy in the log, for when the artifact can't be downloaded.
sips -Z 700 -s format jpeg -s formatOptions 50 "$out/driving.png" --out "$out/small.jpg" >/dev/null
echo "SCREENSHOT $(base64 -i "$out/small.jpg" | tr -d '\n')"
wait_for 'BAND \[Arrived\]' 150
# One early and one close alert for the only turn, a bit over 1 km in.
[ "$(grep -c 'BAND \[In .*Stevens Creek' "$out/app.log")" = 2 ]
if grep -q 'BAND \[Off route\]' "$out/app.log"; then echo "Went off route on the exact route"; exit 1; fi
