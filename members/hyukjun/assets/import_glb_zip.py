"""가구 GLB 묶음 확인·교체. 기본은 읽기만, --apply 때 SSD 원본 보관 후 교체."""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import pathlib
import shutil
import struct
import zipfile


def inspect_glb(data):
    if len(data) < 20:
        raise ValueError("GLB 헤더 없음")
    magic, version, size, length, kind = struct.unpack_from("<4sIIII", data)
    if (magic, version, size, kind) != (b"glTF", 2, len(data), 0x4E4F534A):
        raise ValueError("GLB 2.0 헤더 오류")
    doc = json.loads(data[20:20 + length])
    if any(x.get("uri", "").startswith(("http:", "https:")) or
           (x.get("uri") and not x["uri"].startswith("data:"))
           for x in doc.get("buffers", []) + doc.get("images", [])):
        raise ValueError("외부 파일 참조 있음")
    floors = [n.get("name", "") for n in doc.get("nodes", [])
              if n.get("name", "").lower() in ("floor", "ground", "floor_plane")]
    return doc, floors


def without_floor(data):
    """바닥판 leaf 노드의 mesh만 끔. 노드 번호·BIN·가구 재질은 그대로 보존."""
    doc, floors = inspect_glb(data)
    for node in doc.get("nodes", []):
        if node.get("name", "").lower() in ("floor", "ground", "floor_plane"):
            if node.get("children"):
                raise ValueError("바닥판에 자식 노드가 있어 자동 처리할 수 없음")
            node.pop("mesh", None)
    length = struct.unpack_from("<I", data, 12)[0]
    encoded = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    encoded += b" " * (-len(encoded) % 4)
    tail = data[20 + length:]
    result = struct.pack("<4sIII", b"glTF", 2, 20 + len(encoded) + len(tail), len(encoded))
    result += struct.pack("<I", 0x4E4F534A) + encoded + tail
    inspect_glb(result)
    return result, len(floors)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archive", type=pathlib.Path)
    ap.add_argument("--root", type=pathlib.Path, default=pathlib.Path("D:/cafe-preset"))
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    root = a.root.resolve()
    target = (root / "assets/models/v3").resolve()
    target.relative_to(root)
    manifest = pathlib.Path(__file__).parent / "ASSETS.csv"
    with manifest.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fields, rows = reader.fieldnames, list(reader)
    payload = {}
    originals = {}
    floor_count = 0
    with zipfile.ZipFile(a.archive) as z:
        for entry in z.infolist():
            if entry.is_dir():
                continue
            p = pathlib.PurePosixPath(entry.filename)
            if p.suffix.lower() != ".glb":
                raise ValueError(f"GLB 외 파일: {p}")
            if len(p.parts) != 2 or p.parts[0] != "glb" or p.name in payload:
                raise ValueError(f"예상과 다른 파일 경로: {p}")
            data = z.read(entry)
            originals[p.name] = data
            data, removed = without_floor(data)
            floor_count += removed
            if not (target / p.name).is_file():
                raise ValueError(f"기존 모델에 없는 이름: {p.name}")
            if not any(r["file"] == f"models/v3/{p.name}" for r in rows):
                raise ValueError(f"출처 목록에 없는 이름: {p.name}")
            payload[p.name] = data
    if not payload:
        raise ValueError("가구 없음")
    changed = [n for n, d in payload.items() if (target / n).read_bytes() != d]
    print(json.dumps({"files": len(payload), "changed": len(changed),
                      "floor_meshes_removed": floor_count,
                      "bytes": sum(map(len, payload.values())), "apply": a.apply}, ensure_ascii=False))
    if not a.apply:
        return
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup = root / "old" / f"models_v3_before_glb_{stamp}"
    incoming = root / "incoming" / f"glb_{stamp}"
    backup.mkdir(parents=True, exist_ok=False)
    incoming.mkdir(parents=True, exist_ok=False)
    shutil.copy2(a.archive, incoming / a.archive.name)
    shutil.copy2(manifest, backup / "ASSETS.csv")
    for name, data in payload.items():
        shutil.copy2(target / name, backup / name)
        (incoming / name).write_bytes(originals[name])
    for name, data in payload.items():
        (target / name).write_bytes(data)
        if hashlib.sha256((target / name).read_bytes()).digest() != hashlib.sha256(data).digest():
            raise IOError(f"교체 확인 실패: {name}")
    for row in rows:
        if row["file"] in {f"models/v3/{n}" for n in payload}:
            row.update(source_url="-", author=f"혁준 제공 {a.archive.name} (제작자 확인 필요)",
                       license="확인 필요", changed=f"glb.zip 교체·floor mesh 숨김, 이전 모델: {backup.as_posix()}",
                       date=dt.date.today().isoformat())
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    manifest.write_text(buf.getvalue(), encoding="utf-8", newline="")
    print(f"교체·해시 확인 완료: {len(payload)}개, 이전 모델: {backup}")


if __name__ == "__main__":
    main()
