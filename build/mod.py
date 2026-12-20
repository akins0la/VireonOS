#!/usr/bin/env python3
"""Apply VireonOS changes to an unpacked (footer-erased, unshared) phh GSI system image.
Writes debugfs commands to edit.cmds; run them with: debugfs -w -f edit.cmds system.img
Usage: mod.py IMAGE VERSION BUILD_DATE_UTC ASSETS_DIR OWNER/REPO
"""
import subprocess, sys, re, os, time

IMG, VERSION, BUILD_DATE, ASSETS, REPO = sys.argv[1:6]
OTA_URL = f"https://github.com/{REPO}/releases/latest/download/ota.json"

def dbg(cmd):
    return subprocess.run(['debugfs', '-R', cmd, IMG], capture_output=True, text=True).stdout

def attrs(p):
    s = dbg(f'stat {p}')
    mode = re.search(r'Mode:\s+0?([0-7]{3,4})', s).group(1)[-3:]
    uid = re.search(r'User:\s+(\d+)', s).group(1)
    gid = re.search(r'Group:\s+(\d+)', s).group(1)
    ea = re.search(r'security\.selinux \(\d+\) = "([^"\\]+)', dbg(f'ea_list {p}')).group(1)
    return mode, uid, gid, ea

cmds = []
def ctxfile(ctx):
    name = 'ctx_' + re.sub(r'[^a-z0-9]', '_', ctx) + '.bin'
    with open(name, 'wb') as f:
        f.write(ctx.encode() + b'\0')
    return name

def replace(path, data):
    mode, uid, gid, ea = attrs(path)
    d, b = os.path.split(path)
    tmp = 'new' + path.replace('/', '_')
    with open(tmp, 'w') as f:
        f.write(data)
    cmds.extend([f'rm {path}', f'cd {d}', f'write {tmp} {b}', 'cd /',
                 f'sif {path} mode 0100{mode}', f'sif {path} uid {uid}', f'sif {path} gid {gid}',
                 f'ea_set -f {ctxfile(ea)} {path} security.selinux'])
    print(f'replace {path} mode={mode} uid={uid} gid={gid} ctx={ea}')

def add(path, src, mode='644', ctx='u:object_r:system_file:s0'):
    d, b = os.path.split(path)
    cmds.extend([f'cd {d}', f'write {src} {b}', 'cd /', f'sif {path} mode 0100{mode}',
                 f'sif {path} uid 0', f'sif {path} gid 0', f'ea_set -f {ctxfile(ctx)} {path} security.selinux'])
    print(f'add {path}')

def cat(p):
    return dbg(f'cat {p}')

def setprop(text, key, value):
    pat = re.compile(rf'^{re.escape(key)}=.*$', re.M)
    if pat.search(text):
        return pat.sub(f'{key}={value}', text)
    return text.rstrip('\n') + f'\n{key}={value}\n'

date_str = time.strftime('%a %b %d %H:%M:%S UTC %Y', time.gmtime(int(BUILD_DATE)))

# 1. /system/build.prop: name, version, build date (drives the updater), update URL
s = cat('/system/build.prop')
s = setprop(s, 'ro.build.display.id', f'VireonOS {VERSION} (Android 12, Treble base)')
for k in ('ro.system.build.date.utc', 'ro.build.date.utc'):
    s = setprop(s, k, BUILD_DATE)
for k in ('ro.system.build.date', 'ro.build.date'):
    s = setprop(s, k, date_str)
s = setprop(s, 'ro.system.ota.json_url', OTA_URL)
s = setprop(s, 'ro.vireon.version', VERSION)
replace('/system/build.prop', s)

# 2. Model name
for p in ('/system/product/etc/build.prop', '/system/system_ext/etc/build.prop'):
    s = cat(p)
    assert 'model=Phh-Treble vanilla' in s, p
    replace(p, s.replace('model=Phh-Treble vanilla', 'model=VireonOS'))

# 3. Safety: never offer updates while running as a DSU test (the updater would overwrite the host system)
s = cat('/system/bin/rw-system.sh')
assert s.startswith('#!/system/bin/sh\n')
guard = ('#!/system/bin/sh\n\n# VireonOS: no system updates while running as a DSU test image\n'
         'if [ "$(getprop ro.gsid.image_running)" = 1 ];then\n'
         '    resetprop_phh ro.system.ota.json_url "https://updates-disabled-in-dsu.invalid/"\nfi\n')
replace('/system/bin/rw-system.sh', guard + s[len('#!/system/bin/sh\n'):])

# 4. Dark theme by default (only if the user never chose a theme)
s = cat('/system/bin/phh-on-boot.sh')
anchor = 'setprop ctl.stop storageproxyd\n'
assert anchor in s
s = s.replace(anchor, anchor + '\n# VireonOS: dark theme by default (only if the user never chose one)\n'
              'if [ "$(settings get secure ui_night_mode)" = "null" ];then\n    cmd uimode night yes\nfi\n', 1)
replace('/system/bin/phh-on-boot.sh', s)

# 5. Boot animation
cmds.extend(['mkdir /system/media', 'sif /system/media mode 040755', 'sif /system/media uid 0', 'sif /system/media gid 0',
             f'ea_set -f {ctxfile("u:object_r:system_file:s0")} /system/media security.selinux'])
add('/system/media/bootanimation.zip', os.path.join(ASSETS, 'bootanimation.zip'))

with open('edit.cmds', 'w') as f:
    f.write('\n'.join(cmds) + '\n')
