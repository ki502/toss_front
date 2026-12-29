#!/bin/sh
set -eu
cd "$(dirname "$0")"
tools="${ANDROID_HOME:?}/build-tools/35.0.0"
api="$ANDROID_HOME/platforms/android-35/android.jar"
lib=${PAY_JAR:?}
mkdir -p out
javac --release 11 -classpath "$api:$lib" -d out Probe.java
"$tools/d8" --min-api 30 --lib "$api" --output out out/io/bugcity/slotprobe/Probe.class "$lib"
"$tools/aapt2" link -I "$api" --manifest AndroidManifest.xml -o out/app.apk
(cd out && zip -q app.apk classes.dex)
"$tools/zipalign" -f 4 out/app.apk out/aligned.apk
"$tools/apksigner" sign --ks "${PROBE_KEYSTORE:?}" --ks-key-alias "${PROBE_ALIAS:?}" --out out/probe.apk out/aligned.apk
"$tools/apksigner" verify out/probe.apk
"$tools/aapt" dump permissions out/probe.apk
