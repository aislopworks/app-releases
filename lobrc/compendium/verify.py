#!/usr/bin/env python3
"""Verify the single public Compendium artifact before publishing it."""

import base64
import binascii
import hashlib
import json
import math
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parent
FEED = "https://raw.githubusercontent.com/aislopworks/app-releases/main/lobrc/roster/"
GEMINI = "https://generativelanguage.googleapis.com/v1beta/interactions"
ANTHROPIC = "https://api.anthropic.com/v1/messages"
KEY_FIELDS = {"claude-key", "gemini-key", "gemini-key-backup"}
MODEL_LISTS = {
    "https://api.anthropic.com/v1/models?limit=1000",
    "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000",
}
# Pin the reviewed unminified provider table and checkKey through its closing brace.
# This binds GET, per-provider headers, redirect policy, no body and cancellation.
# Recheck both providers before approving a source change to this block.
KEY_CHECK_SHA256 = "09833e5eb8f694167c897c4f3a443566f0c6eb428c14b15f1be69fbe6e71ccf5"
SVG_NAMESPACE = "http://www.w3.org/2000/svg"
# Bloodrite v1.001 may be embedded only in the two documents of this single HTML.
# Keep the raw fonts out of the public tree and disallow arbitrary font payloads.
BLOODRITE = {
    "d50b7844866786fa7b1cccc249637d49bcd2d2480d1ddf92922d8144db4eca80",
    "90c44882325752a98102b46ac3a4c044d8e134d8e944b2bd5b823cac715408f9",
}
BLOODRITE_NOTICE = "05f3244d8a11be75d86fc1ca51aacd633e1aea8a075ebf4d47736bcabf68807b"
FONT_INFORMATION = {
    "http://scripts.sil.org/OFL",
    "https://scripts.sil.org/OFL",
    "http://openfontlicense.org",
    "https://openfontlicense.org",
    "https://openfontlicense.org/open-font-license-official-text/",
}
BASE64 = r"[A-Za-z0-9+/]+={0,2}"
ID = re.compile(r"[A-Za-z0-9_.-]+")
SOURCE = re.compile(
    r"(?:sim/Runtime/(?:Content|Run/Pve)/[A-Za-z0-9_][A-Za-z0-9_.-]*\.cs"
    r"|champions/[A-Za-z0-9_-]+/run/biome\.json"
    r"|tools/champion-creator/roster/roster\.json)"
)
SECRET = re.compile(
    r"\b(?:sk-ant-[\w-]{12,}|sk-(?:proj-|svcacct-)?[\w-]{24,}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}|AIza[\w-]{35}"
    r"|xox[baprs]-[A-Za-z0-9-]{12,})\b"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"""|(?:["']?(?:x-(?:goog-)?api-key|(?:gemini|google)[_-]?api[_-]?key|anthropic[_-]?api[_-]?key|api[_-]?key|authorization|access[_-]?token)["']?)"""
    r"""\s*[:=]\s*["'][^"'\r\n]{12,}["']""",
    re.IGNORECASE,
)
PRIVATE_PATH = re.compile(
    r"\b[A-Z]:[/\\]+(?:Users|Documents and Settings|ChatGPT|Windows|home)(?:[/\\]+|\b)"
    r"|(?:file:/+|/(?:Users|home|root|private/var/folders)/|~[/\\]+(?:\.config|\.ssh|\.codex)/)"
    r"|\\\\[\w.-]+\\(?:Users|Home|Documents)\\"
    r"|(?:^|[/\\])(?:\.codex|AppData|LocalAppData|private-drafts)(?:[/\\]|\b)"
    r"|(?:[/\\]|\b)(?:champion[_-]drafts?|reference[_-](?:art|pictures?|images?)|saves?)(?:[/\\][\w.-]+)",
    re.IGNORECASE,
)
OBSOLETE = re.compile(
    r"\b(?:passcode|friends?[-_ ]?(?:build|mode|edition|release|key|bundle)|"
    r"password[-_ ]?(?:gate|prompt|wrap)|unlock[-_ ]?compendium|encrypted[-_ ]?payload)\b",
    re.IGNORECASE,
)
NETWORK_API = re.compile(
    r"\b(?:XMLHttpRequest|WebSocket|WebTransport|EventSource|RTCPeerConnection|sendBeacon|"
    r"importScripts|serviceWorker|SharedWorker|eval)\b|\b(?:Worker|import|Function)\s*\("
    r"""|\[\s*["']fetch["']\s*\]"""
)
URL = re.compile(r"""(?:https?|wss?|ftp|file)://[^\s"'`<>;,)\]}]+""", re.IGNORECASE)
ASSET_URL = re.compile(r"""\burl\(\s*(["']?)(.*?)\1\s*\)""", re.IGNORECASE | re.DOTALL)
FETCH = re.compile(r"\bfetch\s*\(\s*([^,\r\n)]+)")
PORTABLE_SOURCE = re.compile(r"\b(?:localhost|127\.0\.0\.1|0\.0\.0\.0)\b", re.IGNORECASE)
UNBUILT = re.compile(r"\b(?:APP_VERSION|FORGE_DATA|FONT_DATA|GRIMOIRE_PAPER|GRIMOIRE_COVER)\b|/\*(?:APP_JS|DATA|ZIP|FONTS|ART)\*/")
PRIVATE_FIELD = re.compile(r"(?:draft|reference|upload|save)[-_ ]*(?:art|picture|image|file|archive|data|zip)", re.IGNORECASE)
SCRIPT_PAYLOAD = re.compile(r"""data\s*:(?:[\w.+-]+/[\w.+-]+|;)|["']([A-Za-z0-9+/]{96,}={0,2})["']""")


class InvalidRelease(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise InvalidRelease(reason)


def decode_utf8(data, label):
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise InvalidRelease(f"{label} must be UTF-8.") from None


def decode_base64(value, label):
    require(isinstance(value, str) and re.fullmatch(BASE64, value), f"Invalid {label} encoding.")
    try:
        data = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise InvalidRelease(f"Invalid {label} encoding.") from None
    require(base64.b64encode(data).decode("ascii") == value, f"Noncanonical {label} encoding.")
    return data


def unique_fields(pairs):
    record = dict(pairs)
    require(len(record) == len(pairs), "Duplicate keys in embedded JSON.")
    return record


def invalid_constant(_):
    raise InvalidRelease("Invalid number in embedded JSON.")


JSON = json.JSONDecoder(object_pairs_hook=unique_fields, parse_constant=invalid_constant)


def read_json(value, label):
    try:
        return JSON.decode(value)
    except json.JSONDecodeError:
        raise InvalidRelease(f"Invalid {label} JSON.") from None


def verify_text(value, label, allowed_urls=()):
    # Inspect common escaped forms emitted by JSON, JavaScript and CSS.
    decoded = unquote(value).replace(r"\/", "/")
    decoded = re.sub(r"\\(?:u00|x)([0-7][\da-fA-F])", lambda m: chr(int(m[1], 16)), decoded)
    require(not SECRET.search(decoded), f"Possible embedded credential in {label}.")
    require(not PRIVATE_PATH.search(decoded), f"Possible private path or local content in {label}.")
    require(not OBSOLETE.search(decoded), f"Obsolete access-controlled build code in {label}.")
    require(not PORTABLE_SOURCE.search(decoded), f"Local development server address in {label}.")
    for match in URL.finditer(decoded):
        require(match[0].rstrip(".") in allowed_urls, f"Unexpected external address in {label}.")


def verify_image(value, kind, label):
    data = decode_base64(value, label)
    if kind == "image/webp":
        require(
            len(data) >= 20 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
            and int.from_bytes(data[4:8], "little") + 8 == len(data),
            f"Invalid WebP container in {label}.",
        )
        verify_raster_chunks(data, kind, label)
        return
    if kind == "image/png":
        require(
            data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
            and data.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82"),
            f"Invalid PNG container in {label}.",
        )
        verify_raster_chunks(data, kind, label)
        return
    if kind == "font/woff2":
        require(
            len(data) >= 48 and data[:4] == b"wOF2" and int.from_bytes(data[8:12], "big") == len(data),
            f"Invalid font container in {label}.",
        )
        return
    raise InvalidRelease(f"Unsupported embedded asset type in {label}.")


def verify_raster_chunks(data, kind, label):
    if kind == "image/webp":
        position = 12
        image_tags = {b"VP8 ", b"VP8L"}
        allowed_tags = image_tags | {b"VP8X", b"ALPH", b"ICCP"}
    else:
        position = 8
        image_tags = {b"IDAT"}
        allowed_tags = image_tags | {b"IHDR", b"IEND", b"PLTE", b"tRNS", b"cHRM", b"gAMA",
                                     b"iCCP", b"sRGB", b"pHYs", b"sBIT", b"bKGD", b"caBX"}
    have_image = False
    while position < len(data):
        require(len(data) - position >= 8, f"Truncated embedded artwork in {label}.")
        start = position
        if kind == "image/webp":
            tag = data[start:start + 4]
            length = int.from_bytes(data[start + 4:start + 8], "little")
            position += 8 + length + length % 2
        else:
            length = int.from_bytes(data[start:start + 4], "big")
            tag = data[start + 4:start + 8]
            position += 12 + length
            require(position <= len(data) and int.from_bytes(data[position - 4:position], "big")
                    == binascii.crc32(data[start + 4:position - 4]),
                    f"Corrupt PNG chunk in {label}.")
            require(tag != b"IEND" or position == len(data), f"Unexpected trailing data in {label}.")
        require(position <= len(data) and tag in allowed_tags, f"Unexpected artwork metadata in {label}.")
        have_image |= tag in image_tags
    require(have_image, f"Missing raster content in {label}.")


class Document(HTMLParser):
    def __init__(self, value, label, editor=False):
        super().__init__(convert_charrefs=True)
        self.label = label
        self.editor = editor
        self.scripts = []
        self.styles = []
        self.current = None
        self.frames = 0
        self.key_fields = set()
        self.feed(value)
        self.close()
        require(len(self.scripts) == 1 and self.styles, f"Missing inline application or styling in {label}.")
        require(self.current is None, f"Unclosed script or style in {label}.")

    def handle_starttag(self, tag, pairs):
        attrs = dict(pairs)
        require(len(attrs) == len(pairs), f"Duplicate HTML attribute in {self.label}.")
        require(tag not in {"base", "link", "object", "embed", "portal", "fencedframe", "form"},
                f"Unexpected browser resource or submission element in {self.label}.")
        require(not (tag == "meta" and (attrs.get("http-equiv") or "").lower() == "refresh"),
                f"Unexpected navigation in {self.label}.")
        for attr, value in pairs:
            require(not attr.startswith("on"), f"Unexpected inline event in {self.label}.")
            if attr in {"src", "srcdoc", "srcset", "href", "xlink:href", "action", "formaction", "ping", "poster", "background"}:
                require(attr == "href" and value and value.startswith("#"),
                        f"Unexpected linked resource in {self.label}.")
            if attr == "style" and value:
                self.styles.append(value)
        if tag in {"script", "style"}:
            require(self.current is None, f"Nested script or style in {self.label}.")
            self.current = tag
            (self.scripts if tag == "script" else self.styles).append("")
        if tag == "iframe":
            require(not self.editor and attrs.get("title") == "Champion editor" and "hidden" in attrs,
                    f"Unexpected embedded frame in {self.label}.")
            self.frames += 1
        password = tag == "input" and (attrs.get("type") or "").lower() == "password"
        if password or attrs.get("id") in KEY_FIELDS:
            require(password and not self.editor and attrs.get("id") in KEY_FIELDS
                    and attrs["id"] not in self.key_fields and not attrs.get("value"),
                    f"Unexpected password prompt or populated key field in {self.label}.")
            self.key_fields.add(attrs["id"])

    def handle_endtag(self, tag):
        if self.current == tag:
            self.current = None

    def handle_data(self, data):
        if self.current == "script":
            self.scripts[-1] += data
        if self.current == "style":
            self.styles[-1] += data


def verify_style(style, label, fonts=None):
    require(not re.search(r"@import\b", style, re.IGNORECASE), f"Unexpected stylesheet import in {label}.")
    for match in ASSET_URL.finditer(style):
        url = match[2].strip()
        font = re.fullmatch(rf"data:font/ttf;base64,({BASE64})", url)
        if font:
            require(fonts is not None, f"Unexpected font in {label}.")
            digest = hashlib.sha256(decode_base64(font[1], "Bloodrite")).hexdigest()
            require(digest in BLOODRITE and digest not in fonts, f"Unknown or repeated typeface in {label}.")
            fonts.add(digest)
            continue
        image = re.fullmatch(rf"data:(image/(?:png|webp)|font/woff2);base64,({BASE64})", url)
        if image:
            require(fonts is None or image[1] != "font/woff2", f"Unexpected legacy font in {label}.")
            if label == "Compendium styles":
                require(image[1] in {"image/png", "font/woff2"}, "Unexpected asset type in Compendium styles.")
            if label == "editor styles" and image[1] != "font/woff2":
                name = re.search(r"--a-([a-z0-9-]+):\s*$", style[max(0, match.start() - 70):match.start()])
                require(image[1] == "image/webp" and name and not re.search(
                    r"draft|reference|upload|private", name[1]), "Unexpected named graphic in editor styles.")
            verify_image(image[2], image[1], label)
        else:
            svg = unquote(url).removeprefix("data:image/svg+xml,")
            require(url.startswith("data:image/svg+xml,") and re.fullmatch(
                r"""<svg xmlns=['"]http://www\.w3\.org/2000/svg['"] viewBox=['"][\d .-]+['"]>(?:<path [\w .,#'="\-]+/>)+</svg>""", svg
            ), f"Unexpected stylesheet resource in {label}.")


def verify_styles(styles, label, version):
    fonts = set() if tuple(map(int, version.split("."))) >= (1, 8) else None
    for style in styles:
        verify_style(style, label, fonts)
    if fonts is not None:
        require(fonts == BLOODRITE, f"Missing Bloodrite font in {label}.")
        comments = (m[1] for style in styles for m in re.finditer(r"/\*(.*?)\*/", style, re.DOTALL))
        require(any(hashlib.sha256(c.replace("\r\n", "\n").encode("utf-8")).hexdigest() == BLOODRITE_NOTICE
                    for c in comments), f"Missing Bloodrite notice in {label}.")


def verify_snapshot(value, version):
    data = read_json(value, "embedded snapshot")
    require(isinstance(data, dict) and set(data) == {"revision", "version", "entries", "release", "rosterPublishedAt"},
            "Unexpected snapshot content or metadata.")
    require(data["release"] == version, "Snapshot app version does not match VERSION.")
    require(isinstance(data["revision"], str) and re.fullmatch(r"[a-f0-9]{40}", data["revision"]),
            "Invalid source revision in snapshot.")
    require(isinstance(data["version"], str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", data["version"]),
            "Invalid game version in snapshot.")
    require(isinstance(data["rosterPublishedAt"], str) and re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:Z|[+-]\d\d:\d\d)", data["rosterPublishedAt"]),
        "Invalid source timestamp in snapshot.")
    entries = data["entries"]
    require(isinstance(entries, list) and entries, "Missing snapshot collection.")
    ids, owners, champions = set(), set(), set()
    for entry in entries:
        require(isinstance(entry, dict) and {"id", "kind", "name", "source", "fields"} <= entry.keys()
                and entry.keys() <= {"id", "kind", "name", "source", "fields", "art", "owner"},
                "Unexpected data in a snapshot entry.")
        name, kind, ident, source = (entry[key] for key in ("name", "kind", "id", "source"))
        require(isinstance(ident, str) and ID.fullmatch(ident) and ident not in ids, "Invalid or duplicate entry ID.")
        ids.add(ident)
        require(isinstance(kind, str) and kind in {"Champion", "Skill", "Boss", "Enemy", "Term"},
                "Unexpected snapshot collection kind.")
        require(isinstance(source, str) and SOURCE.fullmatch(source), "Unexpected snapshot source.")
        require(isinstance(name, str) and name.strip(), "Missing entry name.")
        verify_text(name, "collection name")
        fields = entry["fields"]
        require(isinstance(fields, dict) and fields, "Missing snapshot fields.")
        for field, text in fields.items():
            require(not PRIVATE_FIELD.search(field) and type(text) in {str, int, float}
                    and (type(text) is not float or math.isfinite(text)),
                    "Unexpected draft or reference content in snapshot.")
            verify_text(field, "collection field")
            if isinstance(text, str):
                require(not SCRIPT_PAYLOAD.search(text), "Unexpected embedded data in a collection field.")
                verify_text(text, "collection field")
        if kind == "Skill":
            owner = entry.get("owner")
            require(isinstance(owner, str) and ID.fullmatch(owner), "Missing skill owner.")
            owners.add(owner)
        else:
            require("owner" not in entry, "Unexpected owner for a standalone entry.")
        art = entry.get("art", "")
        require(isinstance(art, str), "Unexpected artwork metadata.")
        if kind == "Champion":
            require(re.fullmatch(r"CH\d{3}", ident) and art, "Missing numbered champion or its artwork.")
            champions.add(ident)
        if ident == "BOSS_SANTA":
            require(art, "Missing Frostyard artwork.")
        if art:
            image = re.fullmatch(rf"data:(image/(?:png|webp));base64,({BASE64})", art)
            require(image and (kind in {"Champion", "Skill"} and image[1] == "image/webp"
                    or ident == "BOSS_SANTA" and kind == "Boss" and image[1] == "image/png"
                    and source == "sim/Runtime/Content/BossContent.cs"),
                    "Unexpected art for the snapshot entry kind or source.")
            verify_image(image[2], image[1], "snapshot artwork")
    require(champions and owners <= ids, "Missing champions or unresolved skill owner in snapshot.")


def has_key_check(version):
    return tuple(map(int, version.split("."))) >= (1, 7)


def verify_key_check(script):
    # The outer document only lists models. The embedded editor sends generation requests.
    script = script.replace("\r\n", "\n")
    start = script.find("const keyChecks = {")
    end = script.find("\n// One line for the Settings status.", start)
    require(0 <= start < end, "Missing model-list check.")
    block = script[start:end]
    require(hashlib.sha256(block.encode("utf-8")).hexdigest() == KEY_CHECK_SHA256,
            "The reviewed model-list destinations, headers or check logic changed.")
    rest = script[:start] + script[end:]
    require("keyChecks" not in rest and all(url not in rest for url in MODEL_LISTS),
            "Unexpected provider configuration outside the model-list check.")
    return rest


def verify_script(script, label, editor, version="1.6"):
    checking = not editor and has_key_check(version)
    allowed = {ANTHROPIC, GEMINI} if editor else {FEED}
    if checking:
        allowed.update(MODEL_LISTS)
    verify_text(script, label, allowed)
    require(not NETWORK_API.search(script), f"Unexpected browser network or script loading API in {label}.")
    for match in SCRIPT_PAYLOAD.finditer(script):
        # A URL prefix alone is used when accepting an image selected in the editor.
        require(match[1] is None and not re.match(r"[\w.+/;-]*,(?:[A-Za-z0-9+/]{32}|%[0-9a-f]{2})",
                    script[match.end():], re.IGNORECASE), f"Unexpected bundled data in {label}.")
    if checking:
        script = verify_key_check(script)
    calls = list(FETCH.finditer(script))
    require(len(calls) == (2 if editor else 1), f"Unexpected number of requests in {label}.")
    if editor:
        endpoints = {ANTHROPIC: "x-api-key", GEMINI: "x-goog-api-key"}
        for call in calls:
            target = call[1].strip()
            require(re.fullmatch(r"[\w$]+", target), "Expected a constant API destination.")
            bindings = re.findall(
                rf"""(?<![\w$]){re.escape(target)}\s*=\s*["']([^"']+)["']""", script)
            require(len(bindings) == 1 and bindings[0] in endpoints,
                    "Unexpected, repeated or missing image or writing provider.")
            header = endpoints.pop(bindings[0])
            options = re.match(r"""\s*,\s*\{([^{}]*)headers\s*:\s*\{([^{}]*)\}""", script[call.end():])
            require(options and all(re.search(rf"""\b{k}\s*:\s*["']{v}["']""", options[1])
                                    for k, v in (("method", "POST"), ("credentials", "omit"),
                                                 ("redirect", "error"), ("cache", "no-store"),
                                                 ("referrerPolicy", "no-referrer"))),
                    "Unexpected editor request options.")
            require(re.findall(r"""["'](x-(?:goog-)?api-key)["']\s*:""", options[2], re.I) == [header]
                    and re.search(rf"""["']{header}["']\s*:\s*[\w$]+(?:,|$)""", options[2]),
                    "Unexpected credential header for this provider.")
    else:
        require(re.fullmatch(r"""feed\s*\+\s*(["'])roster\.json\1\s*""", calls[0][1])
                and re.search(rf"""\bconst\s+feed\s*=\s*(["']){re.escape(FEED)}\1""", script),
                "The collection request must use the official public roster.")


def verify_html(html, version):
    require(html.lstrip().lower().startswith("<!doctype html>"), "Expected a standalone HTML document.")
    require(f"<h1>Compendium <small>{version}</small></h1>" in html, "The Compendium version label is missing.")
    main = Document(html, "Compendium")
    fields = KEY_FIELDS if has_key_check(version) else {"claude-key", "gemini-key"}
    require(main.frames == 1 and main.key_fields == fields,
            "Missing embedded editor or empty provider key field.")
    require(not UNBUILT.search(html), "Unprocessed Compendium build placeholder.")
    verify_styles(main.styles, "Compendium styles", version)
    allowed = {FEED, SVG_NAMESPACE, *FONT_INFORMATION}
    if has_key_check(version):
        allowed.update(MODEL_LISTS)
        require(all(html.count(url) == 1 for url in MODEL_LISTS), "Unexpected model-list destination count.")
    verify_text(html, "Compendium", allowed)
    snapshot = re.search(r'^const data=([^\r\n]+);\r?\nconst forgeBytes="([^"\r\n]+)";$', main.scripts[0], re.MULTILINE)
    require(snapshot is not None and not main.scripts[0][:snapshot.start()].strip(),
            "Missing the offline snapshot or embedded editor payload at the start of the application.")
    verify_snapshot(snapshot[1], version)
    verify_script(main.scripts[0][snapshot.end():], "Compendium script", editor=False, version=version)

    forge = decode_utf8(decode_base64(snapshot[2], "editor"), "Editor")
    require(forge.lstrip().lower().startswith("<!doctype html>"), "Expected a standalone HTML editor.")
    nested = Document(forge, "embedded editor", editor=True)
    require(not UNBUILT.search(forge), "Unprocessed embedded editor build placeholder.")
    verify_styles(nested.styles, "editor styles", version)
    verify_text(forge, "embedded editor", {ANTHROPIC, GEMINI, SVG_NAMESPACE, *FONT_INFORMATION})
    boot = re.match(r"\s*Object\.assign\(window,", nested.scripts[0])
    require(boot is not None, "Missing embedded editor metadata.")
    try:
        metadata, end = JSON.raw_decode(nested.scripts[0], boot.end())
    except json.JSONDecodeError:
        raise InvalidRelease("Invalid embedded editor metadata.") from None
    require(isinstance(metadata, dict) and set(metadata) == {"__BUILD", "__PLATES"}
            and metadata["__BUILD"] == {"name": f"{version}.0"} and nested.scripts[0][end:end + 2] == ");",
            "Unexpected editor metadata, authored payload or version.")
    plates = metadata["__PLATES"]
    require(isinstance(plates, dict), "Invalid editor plate metadata.")
    for key, payload in plates.items():
        require(ID.fullmatch(key) and not re.search(r"draft|reference|upload|private", key, re.IGNORECASE),
                "Unexpected plate name in editor assets.")
        verify_image(payload, "image/webp", "editor plate")
    verify_script(nested.scripts[0][end + 2:], "editor script", editor=True)


def verify_release(directory):
    version_file = (directory / "VERSION").read_bytes()
    checksum_file = (directory / "SHA256").read_bytes()
    require(re.fullmatch(rb"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\n?", version_file), "Invalid VERSION file.")
    require(re.fullmatch(rb"[a-f0-9]{64}\n?", checksum_file), "Invalid SHA256 file.")
    version = version_file.rstrip(b"\n").decode("ascii")
    filename = f"Compendium_{version}.html"
    expected_names = {filename, "VERSION", "SHA256", "README.md", "release.sh", "verify.py"}
    files = list(directory.iterdir())
    names = {file.name for file in files}
    require(expected_names <= names <= expected_names | {".gitattributes"}
            and all(file.is_file() and not file.is_symlink() for file in files),
            "Unexpected files or missing release files in the distribution directory.")
    contents = (directory / filename).read_bytes()
    require(hashlib.sha256(contents).hexdigest().encode("ascii") == checksum_file.rstrip(b"\n"),
            "Compendium checksum mismatch.")
    verify_html(decode_utf8(contents, "Compendium"), version)
    return filename


def main():
    try:
        filename = verify_release(ROOT)
    except (InvalidRelease, OSError) as exc:
        print(f"Compendium verification failed: {exc}", file=sys.stderr)
        return 1
    print(f"Verified {filename}, checksum, offline collection and embedded editor.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
