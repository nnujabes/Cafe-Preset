"""Copy current source and SSD runtime files; verify every copied byte by SHA256."""
import argparse
import hashlib
import importlib.metadata
import json
import pathlib
import shutil
import subprocess
import zipfile
from datetime import datetime

REPO = pathlib.Path(__file__).resolve().parents[2]
SSD = pathlib.Path('D:/cafe-preset')


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(8 * 1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('output')
    args = parser.parse_args()
    out = pathlib.Path(args.output).resolve()
    if out.exists():
        raise ValueError('Use a new output directory; existing delivery is preserved.')
    out.mkdir(parents=True)
    records = []

    def copy(source, target):
        target.parent.mkdir(parents=True, exist_ok=True)
        before = digest(source)
        shutil.copy2(source, target)
        after = digest(target)
        if before != after:
            raise RuntimeError(str(source))
        records.append({'path': target.relative_to(out).as_posix(), 'bytes': target.stat().st_size,
                        'sha256': after, 'source_verified': True})

    names = subprocess.check_output(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], cwd=REPO).decode('utf-8').split('\0')
    for name in sorted(set(names)):
        if not name:
            continue
        path = pathlib.PurePosixPath(name)
        if any(p in ('.git', '.codex', '.agents', '.aws', '__pycache__', 'node_modules') for p in path.parts):
            continue
        if path.name.startswith('.env') or path.suffix in ('.key', '.pem', '.gguf', '.safetensors'):
            continue
        source = REPO / name
        if source.is_file():
            copy(source, out / 'Cafe-Preset' / name)
    subprocess.run(['git', 'diff', '--binary', 'HEAD'], cwd=REPO, stdout=(out / 'working_changes.patch').open('wb'), check=True)
    base = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=REPO).decode().strip()
    branch = subprocess.check_output(['git', 'branch', '--show-current'], cwd=REPO).decode().strip()
    (out / 'snapshot.json').write_text(json.dumps({'base_commit': base, 'branch': branch,
        'uncommitted_changes_included': True, 'created': datetime.now().isoformat(),
        'excluded_existing_models': ['A.X', 'VL'], 'gpu_inference_tested': False,
        'browser_visual_tested': False}, indent=2), encoding='utf-8')
    with zipfile.ZipFile(out / 'Cafe-Preset_current.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        for file in (out / 'Cafe-Preset').rglob('*'):
            if file.is_file():
                z.write(file, file.relative_to(out))
    roots = ['assets', 'models/spatiallm_cafe_sft_20261209', 'c1_test', 'c1_testset',
             'final/render/v2/spec', 'final/render/v2/layout', 'final/render/v2/cam',
             'c1_audit/rules_1211_final']
    for root in roots:
        source = SSD / root
        if not source.is_dir():
            raise FileNotFoundError(str(source))
        files = [p for p in source.rglob('*') if p.is_file()]
        for file in files:
            copy(file, out / 'SSD_to_D/cafe-preset' / file.relative_to(SSD))
        print(root, len(files), flush=True)
    for name in ['setup_spatiallm.sh', 'setup_mast3r_slam.sh']:
        copy(SSD / 'recon_tools' / name, out / 'SSD_to_D/cafe-preset/recon_tools' / name)
    for name in ['cafe_ax_live_1211.json', 'cafe_modifications_1211.json']:
        import tempfile
        file = pathlib.Path(tempfile.gettempdir(), name)
        if file.exists():
            copy(file, out / 'verification' / name)
    packages = ['numpy', 'scipy', 'shapely', 'matplotlib', 'Pillow', 'jsonschema', 'psutil']
    (out / 'requirements-c1.txt').write_text('\n'.join(n + '==' + importlib.metadata.version(n) for n in packages) + '\n', encoding='utf-8')
    (out / 'SHA256_sources.json').write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({'files': len(records), 'bytes': sum(r['bytes'] for r in records), 'output': str(out)}), flush=True)


if __name__ == '__main__':
    main()
