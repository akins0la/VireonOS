#!/usr/bin/env bash
# Build a VireonOS system image from the phh AOSP 12.1 (v416) GSI.
# Output (in $OUT): VireonOS-<version>-arm64-ab.img.xz, system_raw.gz (for DSU testing), ota.json, SHA256SUMS
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(dirname "$HERE")
VERSION=$(tr -d ' \n' < "$ROOT/VERSION")
REPO=${GITHUB_REPOSITORY:-akins0la/VireonOS}
OUT=${OUT:-$ROOT/out}
BUILD_DATE=${BUILD_DATE:-$(date +%s)}
BASE_URL=https://github.com/phhusson/treble_experimentations/releases/download/v416/system-squeak-arm64-ab-vanilla.img.xz
BASE_SHA256=0d9449a45b25f9327fd139886068adff8c888063f3155f11294f9836788b61f2
VARIANT=treble_arm64_bvS
NAME="VireonOS-${VERSION}-arm64-ab"

mkdir -p "$OUT/work"
cd "$OUT/work"

echo "== 0. Signing key (Android's public AVB test key, fetched from AOSP and checked)"
KEY="$HERE/testkey_rsa2048.pem"
if [ ! -f "$KEY" ]; then
  KEY="$OUT/work/testkey_rsa2048.pem"
  curl -fsSL "https://android.googlesource.com/platform/external/avb/+/refs/tags/android-14.0.0_r75/test/data/testkey_rsa2048.pem?format=TEXT" | base64 -d > "$KEY"
fi
python3 "$HERE/avbtool.py" extract_public_key --key "$KEY" --output pubkey.bin
echo "cdbb77177f731920bbe0a0f94f84d9038ae0617d  pubkey.bin" | sha1sum -c -

echo "== 1. Base image"
if [ -n "${BASE_IMG:-}" ]; then
  cp "$BASE_IMG" base.img
else
  [ -f base.img.xz ] || curl -fL --retry 3 -o base.img.xz "$BASE_URL"
  echo "$BASE_SHA256  base.img.xz" | sha256sum -c -
  xz -dkf base.img.xz
fi
cp base.img system.img

echo "== 2. Unpack (remove old signature, make room, unshare blocks)"
python3 "$HERE/avbtool.py" erase_footer --image system.img
truncate -s $(( $(stat -c %s system.img) + 700*1024*1024 )) system.img
resize2fs system.img
rc=0; e2fsck -fy -E unshare_blocks system.img || rc=$?
[ $rc -le 1 ] || { echo "e2fsck failed ($rc)"; exit 1; }
if dumpe2fs -h system.img 2>/dev/null | grep -q shared_blocks; then echo "unshare failed"; exit 1; fi

echo "== 3. Apply VireonOS changes"
python3 "$HERE/mod.py" system.img "$VERSION" "$BUILD_DATE" "$ROOT/assets" "$REPO"
debugfs -w -f edit.cmds system.img > debugfs.log 2>&1
e2fsck -fn system.img
python3 "$HERE/verify.py" system.img base.img
debugfs -R 'cat /system/build.prop' system.img | grep -E 'display.id|vireon|date.utc|ota.json'

echo "== 4. Shrink and sign"
resize2fs -M system.img
BLOCKS=$(dumpe2fs -h system.img 2>/dev/null | awk '/^Block count/{print $3}')
truncate -s $(( BLOCKS * 4096 )) system.img
e2fsck -fn system.img
PART=$(( ( $(stat -c %s system.img) + 32*1024*1024 + 4095 ) / 4096 * 4096 ))
python3 "$HERE/avbtool.py" add_hashtree_footer --image system.img --partition_name system \
  --partition_size "$PART" --do_not_generate_fec --hash_algorithm sha256 \
  --key "$KEY" --algorithm SHA256_RSA2048 --rollback_index 1656979200 \
  --prop "com.android.build.system.fingerprint:google/treble_arm64_bvS/phhgsi_arm64_ab:12/SQ3A.220705.003.A1/221109:userdebug/test-keys" \
  --prop com.android.build.system.os_version:12 --prop com.android.build.system.security_patch:2022-07-05
python3 "$HERE/avbtool.py" verify_image --image system.img --key "$KEY"
SIZE=$(stat -c %s system.img)

echo "== 5. Package"
xz -T0 -6 -c system.img > "$OUT/$NAME.img.xz"
[ -n "${SKIP_DSU:-}" ] || gzip -1 -c system.img > "$OUT/${NAME}-dsu.gz"
XZSIZE=$(stat -c %s "$OUT/$NAME.img.xz")
cat > "$OUT/ota.json" <<JSON
{
  "version": "VireonOS $VERSION",
  "date": "$BUILD_DATE",
  "variants": [
    {
      "name": "$VARIANT",
      "size": "$XZSIZE",
      "url": "https://github.com/$REPO/releases/download/v$VERSION/$NAME.img.xz"
    }
  ]
}
JSON
cat > "$OUT/build-info.txt" <<INFO
VireonOS $VERSION
Build date (UTC epoch): $BUILD_DATE
System image size (DSU KEY_SYSTEM_SIZE): $SIZE
INFO
(cd "$OUT" && sha256sum "$NAME".img.xz $( [ -n "${SKIP_DSU:-}" ] || echo "${NAME}-dsu.gz" ) ota.json > SHA256SUMS)
cat "$OUT/build-info.txt" "$OUT/ota.json"
