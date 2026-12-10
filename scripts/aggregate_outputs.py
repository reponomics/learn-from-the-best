"""Write reproducible aggregate tables with one adjacent provenance record."""

import hashlib
import json
import platform
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path

from provenance import acquisition_fields, timestamp

ROOT = Path(__file__).resolve().parents[1]


def file_digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def output_names(study):
    names = ['summary.json', 'rankings.csv']
    if study in {'requirements', 'baseline-requirements'}:
        names.append('remaining-rankings.csv')
    return names


def analysis_provenance(directory, study):
    name = 'results.json' if study in {'requirements', 'baseline-requirements'} else 'manifest.json'
    return json.loads((directory / name).read_bytes())['provenance']


def input_files(study, catalog_dir):
    files = {'requirements-catalog.txt': ROOT / 'requirements-catalog.txt'}
    if study != 'languages':
        files.update({f'catalog/{name}': catalog_dir / name for name in ('criteria.json', 'source.json')})
    if study == 'mappings':
        directory = ROOT / 'findings/mappings/upstream'
        files.update({f'mappings/upstream/{path.name}': path for path in sorted(directory.iterdir()) if path.is_file()})
    if study == 'mentions':
        files['mentions/aliases.json'] = ROOT / 'findings/mentions/aliases.json'
    return files


def write_provenance(directory, args, study):
    source = analysis_provenance(directory, study)
    acquisition = source['acquisition']
    times = acquisition_fields(acquisition)
    times.pop('acquired_at')
    code = {f'scripts/{name}': digest for name, digest in source['code_sha256'].items()}
    for name in (f'findings/{study}/run.py', 'scripts/aggregate_outputs.py'):
        code[name] = file_digest(ROOT / name)
    metadata = {
        'format_version': 1, 'study': study, 'analyzed_at': timestamp(), 'python_version': platform.python_version(),
        'source': acquisition.get('source'), 'attribution': acquisition.get('attribution'),
        'license_note': acquisition.get('license_note'),
        'snapshot': {'sha256': acquisition['sha256'], 'projects': acquisition['projects'], **times},
        'code_sha256': code,
        'inputs_sha256': {name: file_digest(path) for name, path in input_files(study, args.catalog_dir).items()},
        'files_sha256': {name: file_digest(directory / name) for name in output_names(study)},
    }
    (directory / 'provenance.json').write_text(json.dumps(metadata, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def check_aggregate_directory(directory, study):
    if directory.exists():
        allowed = {*output_names(study), 'provenance.json'}
        extra = {path.name for path in directory.iterdir()} - allowed
        if extra:
            raise ValueError('Aggregate output directory contains other files: ' + ', '.join(sorted(extra)))


@contextmanager
def study_output(args, study):
    """Keep temporary response evidence out of a requested aggregate directory."""
    if not args.aggregate_only:
        yield args.output_dir
        write_provenance(args.output_dir, args, study)
        return
    check_aggregate_directory(args.output_dir, study)
    with tempfile.TemporaryDirectory(prefix='finding-') as temporary:
        directory = Path(temporary)
        yield directory
        write_provenance(directory, args, study)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for name in [*output_names(study), 'provenance.json']:
            shutil.copyfile(directory / name, args.output_dir / name)
