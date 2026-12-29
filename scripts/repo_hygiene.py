"""Check tracked bytes for probable identifiers. Never print matched data.

This intentionally covers ASCII / punycode mail domains and common credential
formats. It does not decode obfuscated data, arbitrary binary formats or nested
archives. The source ZIP fallback checks regular files outside build caches.
"""
import hashlib
import io
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
# The unmodified upstream attribution includes two public contacts.
ATTRIBUTION = 'hardware/boards/KiCad-footprints-LICENSE.txt'
ATTRIBUTION_SHA = '48a86acd94e857211eac57a51700fc9b3d38539503c282e09ff9e9392fd6503f'
LOCAL = re.compile(rb"[a-z0-9.!#$%&'*+/=?^_\x60{|}~-]{1,64}\Z", re.I)
LABEL = rb'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'
DOMAIN = re.compile(rb'(?:' + LABEL + rb'\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]{2,59})(?![a-z0-9_-])', re.I)
HOME = re.compile(rb'(?:[a-z]:[\\/]+users[\\/]+|/(?:home|Users)/)[^ \t\r\n\\/"<>]+', re.I)
CREDENTIAL = re.compile(rb'(?:gh[pousr]_|github_pat_|AIza|xox[baprs]-)[a-zA-Z0-9_-]{16,}'
                        rb'|-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----')


def first_hit(payload):
    # Bounded slices avoid repeatedly attempting the whole mail pattern on
    # long STEP records and leave specification strings like mOhm@2.5V alone.
    for at in re.finditer(b'@', payload):
        i = at.start()
        if DOMAIN.match(payload[i+1:i+256]) and LOCAL.search(payload[max(0,i-64):i]):
            return 'email', i
    for label, pattern in [('personal path', HOME), ('possible credential', CREDENTIAL)]:
        hit = pattern.search(payload)
        if hit:
            return label, hit.start()
    return None


def inventory(root):
    if (root/'.git').exists():
        names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=root)
        yield from (n.decode('utf-8') for n in names.split(b'\0') if n)
        return
    for item in root.rglob('*'):
        name = item.relative_to(root)
        if name.parts[0] in {'.git', 'build', '.cache'} or '__pycache__' in name.parts:
            continue
        if item.is_symlink() or item.is_file():
            yield name.as_posix()


def inspect_bytes(where, data):
    hit = first_hit(data)
    if hit:
        reason, offset = hit
        line = 1 + data.count(b'\n', 0, offset)
        raise ValueError(f'{reason} in {where} at line {line} (value withheld)')


def inspect_file(rel, raw):
    inspect_bytes('file name', rel.encode())
    if rel == ATTRIBUTION and hashlib.sha256(raw).hexdigest() == ATTRIBUTION_SHA:
        return 0
    inspect_bytes(rel, raw)
    if rel.lower().endswith('.zip'):
        with ZipFile(io.BytesIO(raw)) as z:
            entries = z.infolist()
            if sum(i.file_size for i in entries) > 32*1024*1024:
                raise ValueError(f'oversized ZIP requires manual review in {rel}')
            for n, member in enumerate(entries, 1):
                where = f'{rel} member {n}'
                inspect_bytes(where+' name', member.filename.encode())
                inspect_bytes(where, z.read(member))
            return len(entries)
    return 0


def verify(root=ROOT):
    files = members = 0
    for rel in inventory(root):
        inspect_bytes('file name', rel.encode())
        file = root/rel
        if file.is_symlink() or not file.is_file() or not file.resolve().is_relative_to(root.resolve()):
            raise ValueError('Unreviewed link, missing file or invalid path')
        members += inspect_file(rel, file.read_bytes())
        files += 1
    if not files:
        raise ValueError('No files to review')
    return files, members


if __name__ == '__main__':
    print('Scanned files and ZIP members', verify())
