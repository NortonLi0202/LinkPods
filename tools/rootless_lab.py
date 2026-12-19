"""Windows lab build and read-only ADB evidence. No release keys or native payloads."""
import argparse
import json
import os
import re
import subprocess
import tempfile
import struct
import zlib
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / 'apps/android'
OUT = ROOT / '.local/rootless'
SDK = Path(os.environ.get('ANDROID_HOME', 'D:/AndroidDevTools/android-sdk'))
BT = SDK / 'build-tools/36.0.0'
ANDROID = SDK / 'platforms/android-36/android.jar'
ADB = SDK / 'platform-tools/adb.exe'
APK = OUT / 'LinkPods-v1.4-lab.apk'
PKG = 'lp.pods.lab'


def run(*args):
    subprocess.run(list(map(str, args)), check=True, cwd=ROOT)


def recover_link(output, resources):
    # Some Windows SDK tools crash at ZIP finalization. Require every expected
    # local record, matching CRC/size and an exact end before rebuilding.
    raw = output.read_bytes()
    expected = {'AndroidManifest.xml', 'resources.arsc'}
    expected.update('res/'+p.name[:-5].replace('_','/',1) for p in resources.glob('*.flat')
                    if not p.name.startswith('values'))
    pos = 0
    records = {}
    while pos < len(raw):
        sig, flags, method, crc, size, length, n, extra = struct.unpack_from('<4s2xHH4xIIIHH',raw,pos)
        name = raw[pos+30:pos+30+n].decode()
        if sig != b'PK\x03\x04' or flags or method not in (0,8) or name not in expected:
            raise ValueError('Unexpected archive record')
        expected.remove(name)
        start = pos+30+n+extra
        pos = start+size
        data = raw[start:pos]
        if method == 8:
            data = zlib.decompress(data, -15)
        if len(data) != length or zlib.crc32(data) != crc:
            raise ValueError('Invalid resource '+name)
        records[name] = data
    if expected or pos != len(raw):
        raise ValueError('Incomplete resource archive')
    with zipfile.ZipFile(output, 'w') as z:
        for name, data in records.items():
            z.writestr(name, data)
    print('Verified and repacked',len(records),'linked resources')


def build():
    lib = APP / 'lib/hiddenapibypass-6.2.jar'
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        d = Path(tmp)
        classes, res = d/'classes', d/'res'
        res.mkdir()
        run('javac', '-encoding', 'UTF-8', '-source', 8, '-target', 8, '-classpath',
            str(ANDROID)+os.pathsep+str(lib), '-d', classes, ROOT/'tools/ProfileProbe.java', ROOT/'tools/MediaProbe.java', *sorted((APP/'src').rglob('*.java')))
        run('jar', 'cf', d/'app.jar', '-C', classes, '.')
        run('java', '-cp', BT/'lib/d8.jar', 'com.android.tools.r8.D8', '--min-api', 32,
            '--lib', ANDROID, '--output', d, d/'app.jar', lib)
        manifest = (APP/'AndroidManifest.xml').read_text(encoding='utf8')
        manifest = manifest.replace('package="lp.pods"', f'package="{PKG}"').replace(
            'android:label="@string/app_name"', 'android:label="LinkPods Lab"')
        manifest = re.sub(r'android:versionName="[^"]*"', 'android:versionName="1.4-lab"', manifest, count=1)
        manifest = manifest.replace('</manifest>',
            f'<instrumentation android:name="local.airpods.handoffprobe.ProfileProbe" android:targetPackage="{PKG}" /></manifest>')
        (d/'AndroidManifest.xml').write_text(manifest, encoding='utf8')
        run(BT/'aapt2.exe', 'compile', '--dir', APP/'res', '-o', res)
        try:
            run(BT/'aapt2.exe', 'link', '-I', ANDROID, '--manifest', d/'AndroidManifest.xml',
            '-o', d/'base.apk', *res.glob('*.flat'))
        except subprocess.CalledProcessError as exc:
            if exc.returncode != 0xC0000005:
                raise
            recover_link(d/'base.apk', res)
        with zipfile.ZipFile(d/'base.apk', 'a') as z:
            z.write(d/'classes.dex', 'classes.dex')
        # No native libraries. Align stored entries to four bytes before signing.
        with zipfile.ZipFile(d/'base.apk') as src, zipfile.ZipFile(d/'aligned.apk','w') as dst:
            for entry in src.infolist():
                item = zipfile.ZipInfo(entry.filename)
                offset = dst.fp.tell()+30+len(entry.filename.encode())
                pad = -offset % 4
                if pad:
                    item.extra = struct.pack('<HH', 0xffff, pad) + bytes(pad)
                dst.writestr(item, src.read(entry))
        key = OUT/'debug.jks'
        if not key.exists():
            run('keytool', '-genkeypair', '-keystore', key, '-storepass', 'android',
                '-alias', 'lab', '-keypass', 'android', '-keyalg', 'RSA', '-validity', 3650,
                '-dname', 'CN=LinkPods Lab Debug')
        signer = ['java', '-jar', BT/'lib/apksigner.jar']
        run(*signer, 'sign', '--ks', key, '--ks-pass', 'pass:android', '--out', APK, d/'aligned.apk')
        run(*signer, 'verify', '--verbose', APK)
        print(APK)


def adb(*args):
    return subprocess.check_output([str(ADB), *args], timeout=60, encoding='utf8', errors='replace')


def probe(install=False, serial=None):
    devices = [s.split()[0] for s in adb('devices').splitlines() if s.endswith('\tdevice')]
    report = dict(devices=len(devices), status='no unique authorized device',
                  remote='UNKNOWN', audible='UNKNOWN', timestamp=int(time.time()))
    if serial in devices or (not serial and len(devices) == 1):
        target = serial or devices[0]
        def read(*args):
            return adb('-s', target, *args).strip()
        def prop(key):
            return read('shell', 'getprop', 'ro.'+key)
        report.update(model=prop('product.model'), sdk=prop('build.version.sdk'),
                      oneui=prop('build.version.oneui'), status='snapshot')
        if install:
            if not report['model'].startswith('SM-X81'):
                raise SystemExit('Install restricted to Tab S9')
            report['install'] = read('install', '-r', str(APK))
        for name in [PKG, 'lp.pods']:
            info = read('shell', 'dumpsys', 'package', name)
            report[name] = re.findall(r'BLUETOOTH_(?:CONNECT|SCAN): granted=\w+', info)
        lab_uid = re.search(r'uid:(\d+)', read('shell','pm','list','packages','--user','0','-U',PKG))
        for name, args, pattern in [
            ('audio', ['shell','dumpsys','audio'], r'A2DP|MODE_IN_CALL|MODE_IN_COMMUNICATION'),
            ('bluetooth', ['shell','dumpsys','bluetooth_manager'], r'A2dpService|mConnectionState|ACL_CONNECTED'),
            ('events', ['logcat','-d','--uid='+(lab_uid[1] if lab_uid else '0'),'-v','epoch','AirPodsAutoHandoff:I','*:S'],
             r'ROOTLESS |CDM |A2DP_STATE |SESSION_READY|SESSION_ENDED|HANDOFF_CHECK|EAR_DETECTION|PROFILE ')]:
            if name=='events' and not lab_uid:
                continue
            lines = [re.sub(r'(?i)(?:[0-9a-f]{2}:){5}[0-9a-f]{2}', '[device]', s[:400])
                     for s in read(*args).splitlines() if re.search(pattern, s)]
            report[name] = lines[-60:]
        report['api37_candidate'] = int(report['sdk']) >= 37
    path = OUT/f"snapshot-{time.time_ns()}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    print(report['status'], path)


def assess(action, values):
    if 'failure' in values:
        return 'probe-error'
    if action == 'profile':
        return 'request-only' if values.get('connect') == 'returned true' else 'not-submitted'
    if action == 'cycle':
        return 'profile-restored' if values.get('restored') == '2' and values.get('released') == '0' else 'cycle-incomplete'
    if action == 'media' and values.get('finalProfile') != '2':
        return 'restore-unconfirmed'
    if action == 'remote' and values.get('before') == '2':
        if values.get('toneRoute') != 'true' or values.get('targetRoute') != 'true':
            return 'existing-route-unconfirmed'
        if values.get('afterIdle') != '2' or values.get('finalProfile') != '2':
            return 'existing-link-changed'
        return 'existing-link-retained'
    if 'profileMs' not in values:
        return 'profile-timeout'
    if values.get('targetRoute') != 'true' or int(values.get('pcmFrames','0')) <= 0:
        return 'route-unconfirmed'
    if values.get('afterIdle') != '0':
        return 'release-unconfirmed'
    if action == 'remote' and values.get('toneRoute') != 'true':
        return 'tone-route-unconfirmed'
    if int(values.get('routeMs','999999')) > 2000:
        return 'route-over-2s'
    return 'route-and-release'


def instrument(action):
    if adb('-d','shell','getprop','ro.product.model').strip() != 'SM-X810':
        raise SystemExit('Profile tests restricted to SM-X810')
    flag = dict(profile='off',cycle='once',media='media',remote='remote')[action]
    raw = adb('-d', 'shell', 'am', 'instrument', '-w', '--user', '0',
              '-e', 'cycle', flag, PKG+'/local.airpods.handoffprobe.ProfileProbe')
    values = dict(re.findall(r'^INSTRUMENTATION_RESULT: (\w+)=(.*)$',raw,re.M))
    if 'INSTRUMENTATION_CODE: -1' not in raw:
        values['failure'] = 'instrumentation failed'
    status = assess(action, values)
    report = dict(action=action, observed=values, timestamp=int(time.time()), status=status,
                  audible='UNKNOWN', remote='UNKNOWN')
    path = OUT/f'{action}-{time.time_ns()}.json'
    path.write_text(json.dumps(report,indent=2),encoding='utf8')
    print(raw, status, path, flush=True)
    return status in ('request-only','profile-restored','route-and-release','existing-link-retained')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['build', 'probe', 'install', 'profile', 'cycle', 'media', 'remote'])
    parser.add_argument('--serial')
    parser.add_argument('--rounds',type=int,default=1,help='Only for silent media. Stops at the first failed round.')
    opts = parser.parse_args()
    if not 1 <= opts.rounds <= 100 or (opts.rounds != 1 and opts.action!='media'):
        parser.error('1..100 rounds supported for media only')
    OUT.mkdir(parents=True, exist_ok=True)
    if opts.action in ('build', 'install'):
        build()
    if opts.action in ('profile', 'cycle', 'media', 'remote'):
        if opts.serial:
            parser.error('Instrumentation requires a single USB device, omit --serial')
        for i in range(opts.rounds):
            if i:
                time.sleep(12)
            print(f'Round {i+1}/{opts.rounds}',flush=True)
            if not instrument(opts.action):
                raise SystemExit(1)
    elif opts.action != 'build':
        probe(opts.action == 'install', opts.serial)
