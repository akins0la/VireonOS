#!/usr/bin/env python3
"""Check every file mod.py touched against the expected mode/owner/context. Exit 1 on mismatch."""
import subprocess, sys, re
IMG = sys.argv[1]
expect = {
 '/system/build.prop': ('600', '0', '0', 'u:object_r:system_file:s0'),
 '/system/product/etc/build.prop': ('644', '0', '0', 'u:object_r:system_file:s0'),
 '/system/system_ext/etc/build.prop': ('644', '0', '0', 'u:object_r:system_file:s0'),
 '/system/bin/rw-system.sh': (None, None, None, None),
 '/system/bin/phh-on-boot.sh': ('755', '0', '2000', 'u:object_r:phhsu_exec:s0'),
 '/system/media': ('755', '0', '0', 'u:object_r:system_file:s0'),
 '/system/media/bootanimation.zip': ('644', '0', '0', 'u:object_r:system_file:s0'),
}
base = sys.argv[2] if len(sys.argv) > 2 else None
def dbg(img, c): return subprocess.run(['debugfs','-R',c,img],capture_output=True,text=True).stdout
def attrs(img, p):
    s = dbg(img, f'stat {p}')
    m = re.search(r'Mode:\s+0?([0-7]{3,4})', s)
    if not m: return None
    ea = re.search(r'security\.selinux \(\d+\) = "([^"\\]+)', dbg(img, f'ea_list {p}'))
    return (m.group(1)[-3:], re.search(r'User:\s+(\d+)', s).group(1), re.search(r'Group:\s+(\d+)', s).group(1), ea.group(1) if ea else None)
bad = 0
for p, e in expect.items():
    got = attrs(IMG, p)
    if e[0] is None and base:
        e = attrs(base, p)
    ok = got == e
    bad += not ok
    print(('OK  ' if ok else 'BAD ') + p, got, '' if ok else f'expected {e}')
# content checks
def cat(p): return dbg(IMG, f'cat {p}')
checks = [
 ('/system/build.prop', 'ro.build.display.id=VireonOS '),
 ('/system/build.prop', 'ro.vireon.version='),
 ('/system/build.prop', 'ro.system.ota.json_url=https://github.com/'),
 ('/system/build.prop', 'ro.system.build.fingerprint=google/treble_arm64_bvS'),
 ('/system/product/etc/build.prop', 'ro.product.product.model=VireonOS'),
 ('/system/system_ext/etc/build.prop', 'ro.product.system_ext.model=VireonOS'),
 ('/system/bin/rw-system.sh', 'ro.gsid.image_running'),
 ('/system/bin/rw-system.sh', 'resetprop_phh ro.vndk.version'),
 ('/system/bin/phh-on-boot.sh', 'cmd uimode night yes'),
 ('/system/bin/phh-on-boot.sh', 'Clear looping services'),
]
for p, needle in checks:
    ok = needle in cat(p)
    bad += not ok
    print(('OK  ' if ok else 'BAD ') + f'{p} contains {needle!r}')
# the main build.prop must not have been replaced by another partition's file
if 'ro.product.system_ext.model' in cat('/system/build.prop'):
    print('BAD /system/build.prop has system_ext content'); bad += 1
sys.exit(1 if bad else 0)
