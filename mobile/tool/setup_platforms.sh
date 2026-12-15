#!/usr/bin/env bash
# Generates the android/ and ios/ folders and applies the settings this app needs.
# Usage: ./tool/setup_platforms.sh com.yourbrand.network "Your Brand"
#        ALLOW_HTTP=1 ./tool/setup_platforms.sh ...   (testing against an http:// server)
set -euo pipefail
ORG_ID="${1:-com.example.network}"
APP_LABEL="${2:-Network}"
ORG="${ORG_ID%.*}"

cd "$(dirname "$0")/.."
flutter create --org "$ORG" --project-name network_app --platforms android,ios .

# ---- Android (permissions, app name, optional http)
python3 - "$APP_LABEL" "${ALLOW_HTTP:-0}" <<'PY'
import re, sys
label, allow_http = sys.argv[1], sys.argv[2] == "1"
path = "android/app/src/main/AndroidManifest.xml"
xml = open(path, encoding="utf-8").read()
perms = ""
for perm in ("INTERNET", "CAMERA"):
    if f"android.permission.{perm}" not in xml:
        perms += f'    <uses-permission android:name="android.permission.{perm}"/>\n'
xml = xml.replace("<application", perms + "    <application", 1) if perms else xml
xml = re.sub(r'android:label="[^"]*"', f'android:label="{label}"', xml, count=1)
if allow_http and "usesCleartextTraffic" not in xml:
    xml = xml.replace("<application", '<application android:usesCleartextTraffic="true"', 1)
open(path, "w", encoding="utf-8").write(xml)
PY
# Razorpay needs these keep rules when release builds are shrunk (Flutter picks up proguard-rules.pro).
cat > android/app/proguard-rules.pro <<'PRO'
-keepattributes *Annotation*
-dontwarn com.razorpay.**
-keep class com.razorpay.** {*;}
-optimizations !method/inlining/
-keepclasseswithmembers class * {
  public void onPayment*(...);
}
PRO

# ---- iOS (camera message, apps the app may open, display name)
python3 - "$APP_LABEL" <<'PY'
import plistlib, sys
path = "ios/Runner/Info.plist"
with open(path, "rb") as f:
    p = plistlib.load(f)
p.setdefault("NSCameraUsageDescription", "Scan the meeting QR code to check in")
schemes = p.setdefault("LSApplicationQueriesSchemes", [])
for s in ("upi", "tel", "whatsapp", "https"):
    if s not in schemes:
        schemes.append(s)
p["CFBundleDisplayName"] = sys.argv[1]
with open(path, "wb") as f:
    plistlib.dump(p, f)
PY

# iOS 13 is the lowest version the camera scanner and payment plugins support.
python3 - <<'PY'
import re
path = "ios/Podfile"
try:
    s = open(path, encoding="utf-8").read()
except FileNotFoundError:
    s = None
if s is not None:
    s, n = re.subn(r"^#?\s*platform :ios, '[0-9.]+'", "platform :ios, '13.0'", s, count=1, flags=re.M)
    if n == 0:
        s = "platform :ios, '13.0'\n" + s
    open(path, "w", encoding="utf-8").write(s)
PY

flutter pub get
echo "Done. Next: put a 1024x1024 icon at assets/icon.png and run: dart run flutter_launcher_icons"
