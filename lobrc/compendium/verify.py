"""Validate the public, sealed Friends download without opening the book."""
from pathlib import Path
import base64
import hashlib
import json
import re

if not __debug__:
    raise RuntimeError('Run verification with Python assertions enabled.')
HERE = Path(__file__).resolve().parent
if not all(not p.is_symlink() and p.is_file() for p in HERE.iterdir()):
    raise ValueError('Only regular files are permitted.')
VERSION = (HERE / 'VERSION').read_text(encoding='ascii').strip()
assert re.fullmatch(r'[1-9]\d*\.\d+', VERSION), 'Use a major.minor edition number.'
filename = 'LOBRC_Compendium_Friends_' + VERSION + '.html'
allowed = {'.gitattributes', 'VERSION', 'SHA256', 'release.sh', 'verify.py', 'README.md', filename}
assert all(p.name in allowed and not p.is_symlink() and p.is_file() for p in HERE.iterdir()), 'Unexpected file in the release directory.'
digest = (HERE / 'SHA256').read_text(encoding='ascii').strip()
payload = (HERE / filename).read_bytes()
assert hashlib.sha256(payload).hexdigest() == digest, 'Download checksum mismatch.'
begin = b'<script id="package" type="application/json">'
assert payload.count(begin) == 1
before, block = payload.split(begin)
envelope, end = block.split(b'</script>', 1)
assert len(envelope) < 32 * 1024 * 1024
version, issuer, wrapped, iv, book = json.loads(envelope)
assert version == VERSION
assert json.dumps([version, issuer, wrapped, iv, book], separators=(',', ':')).encode('ascii') == envelope
for value, size in ((issuer, 65), (wrapped, 40), (iv, 12)):
    assert len(base64.b64decode(value, validate=True)) == size
assert len(base64.b64decode(book, validate=True)) > 1024 * 1024
# A shell change needs review. This fingerprint excludes the randomized envelope.
cover = before + begin + b'<!--CAPSULE--></script>' + end
assert hashlib.sha256(cover).hexdigest() == 'a667887ac83bb9851e9317f67ff5f1cc5f2a532f00d4a337e7a1f9c39d60e3e8', 'Review the revised launcher before publishing.'
print('Verified Friends', VERSION, 'sealed download', digest)
