# VireonOS

A custom Android system for the Samsung Galaxy Tab A8 (SM-X200 / SM-X205), built on the
[phhusson AOSP 12.1 GSI (v416)](https://github.com/phhusson/treble_experimentations/releases/tag/v416).

![VireonOS](assets/VireonOS_logo.png)

## What VireonOS changes
- VireonOS name and version in Settings → About
- Model shown as "VireonOS"
- Dark theme by default (only until the user picks a theme)
- VireonOS boot animation (currently blocked by a crash of the stock boot animation program on this tablet)
- Built-in system updates from this repository's releases

## How releases are built
`build/build.sh` downloads the base image, checks its SHA-256, applies `build/mod.py`, verifies the
result with `build/verify.py`, and signs it with `avbtool` and the public AOSP test key.
GitHub Actions runs it whenever `VERSION` changes and publishes the result as a release.
The updater on the tablet reads `ota.json` from the latest release.

To release a new version: make your changes, bump `VERSION`, and push.

## Installing
- **Test next to One UI (DSU):** use the `-dsu.gz` file. Updates are switched off in this mode on purpose,
  because the updater would overwrite the host system.
- **Permanent install:** TWRP → Format Data → Fastboot → `fastboot flash system VireonOS-<version>-arm64-ab.img`.
  Keep the stock Samsung firmware to go back.

Flashing can brick your tablet. Use at your own risk.

## Credits
phhusson / TrebleDroid (GSI and updater), the Android Open Source Project (`avbtool`, test key).
