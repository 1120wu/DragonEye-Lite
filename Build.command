#!/bin/bash
set -eu
cd "$(dirname "$0")"
export MACOSX_DEPLOYMENT_TARGET=15.0
mkdir -p dist
out="dist/DragonEye Lite.app"
if [[ -e "$out" ]]; then echo "请先移走已有的 $out"; exit 1; fi
work=$(mktemp -d "$PWD/dist/build.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
app="$work/DragonEye Lite.app"
r="$app/Contents/Resources"
mkdir -p "$r" "$app/Contents/MacOS"
cp src/*.py LICENSE README.md "$r/"
swift src/Icon.swift "$work/DragonEye.iconset"
iconutil -c icns "$work/DragonEye.iconset" -o "$r/DragonEye.icns"
swiftc -O src/Caption.swift -o "$r/Caption"
swiftc -O src/Analyze.swift -o "$r/Analyze"
swiftc -parse-as-library -swift-version 5 -O src/Queue.swift src/main.swift -o "$app/Contents/MacOS/DragonEyeLite"
cp Info.plist "$app/Contents/"
codesign --force -s - "$app"
mv "$app" "$out"
echo "已生成 $out"
