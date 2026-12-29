"""Apply NeoTraining's narrow compatibility patch to an existing TrainingMod installation."""
import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from datetime import datetime
from xml.etree import ElementTree as ET

VERSION = "0.1.0"
TRAIN = Path("Mods/NeoScavExtended/TrainingMod")
OVERRIDE = Path("Mods/NeoScavExtended/NSEoverride/data")
ROWS = re.compile(rb'<table\s+name="([^"]+)">.*?</table>', re.S)
MOD_LINE = re.compile(rb'&strModName(\d+)=([^&\r\n]+)&strModURL(\d+)=([^\r\n]+)')
COURSES = {
    "3010": "3100", "4010": "4100", "5010": "5100",
    "6010": "6100", "7010": "7100", "7020": "7200",
}
FINAL_COUNTS = {"3010": 10, "4010": 12, "5010": 10, "6010": 10, "7010": 10, "7020": 7}


def fields(row):
    cols = row.findall("column")
    d = {c.attrib["name"]: c.text or "" for c in cols}
    if len(d) != len(cols):
        raise ValueError("Duplicate column")
    return d


def rows(data):
    # Preserve unrelated duplicate rows (official NSE 7.4.8 includes one).
    # Mutated rows must still be unique, enforced by row_block.
    root = ET.fromstring(data)
    out = {}
    for row in root.findall(".//table"):
        d = fields(row)
        key = (row.attrib["name"], d.get("id", d.get("nID")))
        if key[1] is None:
            raise ValueError(f"Missing row ID {key}")
        original = key
        occurrence = 2
        while key in out:
            key = original + (occurrence,)
            occurrence += 1
        out[key] = d
    return out


def row_block(data, table, ident, optional=False):
    found = []
    for match in ROWS.finditer(data):
        if match.group(1).decode() != table:
            continue
        item = fields(ET.fromstring(match.group()))
        if item.get("id") == ident:
            found.append(match.group())
    if len(found) == 1:
        return found[0]
    if optional and not found:
        return None
    raise ValueError(f"Expected exactly one {table}:{ident}; got {len(found)}")


def set_field(block, field, value):
    rx = re.compile(rb'(<column name="' + field.encode() + rb'">)(.*?)(</column>)', re.S)
    # All new values are token strings, never arbitrary XML.
    if any(c in value for c in "<>&"):
        raise ValueError("Unexpected XML special character in token string")
    new, count = rx.subn(lambda m: m.group(1) + value.encode() + m.group(3), block)
    if count != 1:
        raise ValueError(f"Expected one explicit field {field}")
    return new


def change_field(data, table, ident, field, value):
    old = row_block(data, table, ident)
    return data.replace(old, set_field(old, field, value), 1)


def ensure_response(block, token, target, fallback):
    val = fields(ET.fromstring(block))["aResponses"]
    parts = val.split(",")
    addition = f"{token}x1={target}x1x0x0x0"
    default = f"={fallback}x1x0x0x0"
    if parts.count(default) != 1:
        raise ValueError(f"Unexpected fallback response for {fallback}")
    collisions = [p for p in parts if p.startswith(token + "x") or "=" + target + "x" in p]
    if collisions:
        if collisions == [addition]:
            return block
        raise ValueError(f"Conflicting response {collisions}")
    parts.insert(parts.index(default), addition)
    return set_field(block, "aResponses", ",".join(parts))


def ensure_treasure(data, ident, token):
    block = row_block(data, "treasuretable", ident)
    parts = fields(ET.fromstring(block))["aTreasures"].split(",")
    addition = token + "x1x1"
    existing = [p for p in parts if p.startswith(token + "x")]
    if existing:
        if len(existing) == 1 and existing[0] in (addition, token + "x1.0x1-1"):
            return data
        raise ValueError(f"Conflicting treasure entry {existing}")
    if any(not p for p in parts):
        raise ValueError("Unexpected empty treasure token")
    return change_field(data, "treasuretable", ident, "aTreasures", ",".join(parts + [addition]))


def register_mod(data):
    lines = data.splitlines()
    count = re.fullmatch(rb"nRows=(\d+)", lines[0])
    if not count or len(lines) != int(count.group(1)) + 2:
        raise ValueError("Unrecognized getmods.php row count")
    parsed = [MOD_LINE.fullmatch(line) for line in lines[1:]]
    if any(p is None for p in parsed):
        raise ValueError("Unrecognized getmods.php format")
    names, urls = [], []
    for i, p in enumerate(parsed):
        if p.group(1) != str(i).encode() or p.group(3) != str(i).encode():
            raise ValueError("Nonconsecutive getmods.php indices")
        names.append(p.group(2))
        urls.append(p.group(4))
    if names.count(b"0") != 1:
        raise ValueError("Expected exactly one NSEoverride registration")
    j = names.index(b"0")
    if urls[j] != b"Mods/NeoScavExtended/NSEoverride":
        raise ValueError("Unexpected override registration")
    if b"TRN" in names:
        if names.count(b"TRN") != 1 or names.index(b"TRN") >= j or urls[names.index(b"TRN")] != TRAIN.as_posix().encode():
            raise ValueError("Conflicting TrainingMod registration; preserve save identity")
        return data
    if any(b"trainingmod" in url.lower() for url in urls):
        raise ValueError("Existing TrainingMod uses another namespace; refusing to renumber it")
    names.insert(j,b"TRN")
    urls.insert(j,TRAIN.as_posix().encode())
    eol = b"\r\n" if b"\r\n" in data else b"\n"
    result = [b"nRows=" + str(len(names)-1).encode()]
    for i,(name,url) in enumerate(zip(names,urls)):
        x=str(i).encode()
        result.append(b"&strModName"+x+b"="+name+b"&strModURL"+x+b"="+url)
    return eol.join(result)+ (eol if data.endswith(b"\n") else b"")


def plan(root):
    getmods = root / "getmods.php"
    enc = root / OVERRIDE / "encounters.xml"
    treasure = root / OVERRIDE / "treasuretable.xml"
    training = root / TRAIN / "neogame.xml"
    meta = root / TRAIN / "neoutils-update.json"
    if not (root / TRAIN / "getimages.php").is_file():
        raise ValueError("Install your own TrainingMod first, in " + TRAIN.as_posix())
    originals = {p:p.read_bytes() for p in (getmods, enc, treasure, training)}
    if meta.exists():
        originals[meta] = meta.read_bytes()
    else:
        originals[meta] = None
    e0, t0, tr0 = originals[enc], originals[treasure], originals[training]
    er, ts, tr = rows(e0), rows(t0), rows(tr0)
    train_enc = {"3000","2000"}
    if any(("encounters", n) not in tr for n in train_enc):
        raise ValueError("TrainingMod does not provide both training encounter entry points")
    # Patch original data locally. Preserve existing override rows and official Saginaw fix.
    e = e0
    for ident, token, target in (("1500","90.23","TRN:3000"), ("843","90.28","TRN:2000"), ("844","90.28","TRN:2000")):
        block = row_block(e, "encounters", ident, optional=True)
        if block is None:
            if ident == "1500":
                raise ValueError("NSE ATN override is missing")
            block = row_block((root/"data/encounters.xml").read_bytes(), "encounters", ident)
            candidate = ensure_response(block, token, target, ident)
            e = e.replace(b"</database>", b"\r\n        "+candidate+b"\r\n    </database>", 1)
        else:
            candidate = ensure_response(block, token, target, ident)
            e = e.replace(block,candidate,1)
    t = ensure_treasure(ensure_treasure(t0,"562","90.23"),"85","90.28")
    trdata = tr0
    # Multiple thresholds are separated by semicolons; a comma joins multiple effects at the same threshold.
    # Keep final-only variants and existing milestone markers, as these may belong to another UI.
    for ident, award in COURSES.items():
        col = tr[("conditions", ident)]["aThresholds"]
        final = f"{FINAL_COUNTS[ident]}={award}"
        milestone = []
        for token in re.split("[;,]", col):
            if not re.fullmatch(r"\d+=\d+", token):
                raise ValueError(f"Unrecognized threshold in condition {ident}: {col!r}")
            n, dest = token.split("=")
            if ("conditions",dest) not in tr:
                raise ValueError(f"Missing threshold destination {dest}")
            milestone.append(token)
        if milestone[-1] != final or len(milestone) != len(set(milestone)):
            raise ValueError(f"Unexpected completion threshold for {ident}: {col!r}")
        new = ";".join(milestone)
        if col != new:
            trdata = change_field(trdata,"conditions",ident,"aThresholds",new)
    # Validate every changed XML document and preserve table identity.
    assert rows(trdata).keys() == tr.keys()
    assert rows(t).keys() == ts.keys()
    assert rows(e).keys() == er.keys() | {("encounters","843"),("encounters","844")}
    manifest = {"name":"NeoTraining","version":VERSION,"github":"SeirVed/NeoTraining"}
    if originals[meta] is not None:
        prior = json.loads(originals[meta])
        if prior != manifest:
            raise ValueError("Existing NeoTraining update metadata differs; not overwriting a different package/version")
    updates = {getmods:register_mod(originals[getmods]),enc:e,treasure:t,training:trdata,meta:(originals[meta] if originals[meta] is not None else (json.dumps(manifest,indent=2)+"\n").encode())}
    return originals,{p:b for p,b in updates.items() if originals[p]!=b}


def install(root, apply):
    root = root.resolve(strict=True)
    originals, updates = plan(root)
    for p,b in updates.items():
        if not p.resolve().is_relative_to(root):
            raise ValueError("Refusing a path outside the selected game directory")
        previous = originals[p]
        old_hash = hashlib.sha256(previous).hexdigest() if previous is not None else "(new)"
        print(f"{p.relative_to(root)}: {old_hash} -> {hashlib.sha256(b).hexdigest()}")
    if not apply or not updates:
        print("Dry run: no files written" if not apply else "Already installed; no changes")
        return
    # Recheck before writes, persist backup, use atomic replacement per file and roll back on errors.
    for p in updates:
        if (p.read_bytes() if p.exists() else None) != originals[p]:
            raise ValueError(f"File changed during planning: {p}")
    backup = root / ("NeoTraining-backup-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir()
    for p,b in updates.items():
        prior=originals[p]
        if prior is not None:
            dst=backup/p.relative_to(root)
            dst.parent.mkdir(parents=True,exist_ok=True)
            dst.write_bytes(prior)
    (backup/"changes.json").write_text(json.dumps({str(p.relative_to(root)):hashlib.sha256(originals[p]).hexdigest() if originals[p] is not None else None for p in updates},indent=2),encoding="utf-8")
    written=[]
    def replace(p,b):
        with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
            f.write(b); name=f.name
        try: os.replace(name,p)
        finally:
            if os.path.exists(name): os.unlink(name)
    try:
        for p,b in updates.items():
            replace(p,b); written.append(p)
            if p.read_bytes()!=b: raise OSError(f"Verification failed: {p}")
    except BaseException:
        for p in reversed(written):
            prior=originals[p]
            if prior is None: p.unlink()
            else: replace(p,prior)
        raise
    print(f"Installed. Backup: {backup}")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_directory",type=Path)
    parser.add_argument("--apply",action="store_true",help="Write verified changes; default is read-only")
    args=parser.parse_args()
    try:
        install(args.game_directory,args.apply)
    except (OSError,ValueError,KeyError,ET.ParseError,AssertionError) as e:
        parser.exit(1, f"Patch refused: {e}\n")
