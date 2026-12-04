import hashlib
import json
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from aggregate_outputs import output_names, study_output


class AggregateOutputTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.args = Namespace(output_dir=self.root / 'aggregate', aggregate_only=True, catalog_dir=self.root / 'catalog')
        self.args.catalog_dir.mkdir()
        for name in ('criteria.json', 'source.json'):
            (self.args.catalog_dir / name).write_text('{}')
        self.acquisition = {'sha256': 'a' * 64, 'projects': 2, 'started_at': '2026-12-01T04:00:00Z',
                            'completed_at': '2026-12-01T04:01:00Z', 'source': 'https://www.bestpractices.dev/projects.json',
                            'attribution': 'OpenSSF Best Practices badge contributors', 'license_note': 'CC-BY-3.0+'}

    def generate_fixture(self, directory, study):
        directory.mkdir(parents=True, exist_ok=True)
        metadata = {'provenance': {'acquisition': self.acquisition, 'code_sha256': {'analyzer.py': 'b' * 64}}}
        metadata['projects'] = [{'text': 'DO NOT EXPORT THIS RESPONSE'}]
        name = 'results.json' if study == 'requirements' else 'manifest.json'
        (directory / name).write_text(json.dumps(metadata))
        (directory / 'evidence.jsonl.gz').write_bytes(b'DO NOT EXPORT THIS RESPONSE')
        (directory / 'summary.json').write_text('{"project_count":2}\n')
        for name in output_names(study):
            if name.endswith('.csv'):
                (directory / name).write_text('criterion,projects\ntesting,2\n')

    def test_each_study_exports_only_generated_aggregates_with_checked_provenance(self):
        for study in ('requirements', 'languages', 'mappings', 'coupling', 'mentions'):
            with self.subTest(study=study):
                self.args.output_dir = self.root / study
                with study_output(self.args, study) as working:
                    self.generate_fixture(working, study)
                self.assertFalse(working.exists())
                self.assertEqual({p.name for p in self.args.output_dir.iterdir()}, {*output_names(study), 'provenance.json'})
                metadata = json.loads((self.args.output_dir / 'provenance.json').read_bytes())
                self.assertEqual(metadata['snapshot']['sha256'], self.acquisition['sha256'])
                self.assertEqual(metadata['snapshot']['acquisition_started_at'], self.acquisition['started_at'])
                self.assertEqual(metadata['snapshot']['acquisition_completed_at'], self.acquisition['completed_at'])
                self.assertIn(f'findings/{study}/run.py', metadata['code_sha256'])
                for name, digest in metadata['files_sha256'].items():
                    content = (self.args.output_dir / name).read_bytes()
                    self.assertEqual(hashlib.sha256(content).hexdigest(), digest)
                    self.assertNotIn(b'DO NOT EXPORT', content)
                    self.assertNotIn(self.acquisition['sha256'].encode(), content)

    def test_rerun_reproduces_results_and_records_new_analysis_time(self):
        with patch('aggregate_outputs.timestamp', side_effect=['2026-12-02T10:00:00Z', '2026-12-03T11:00:00Z']):
            results = []
            metadata = []
            for _ in range(2):
                with study_output(self.args, 'languages') as working:
                    self.generate_fixture(working, 'languages')
                results.append({name: (self.args.output_dir / name).read_bytes() for name in output_names('languages')})
                metadata.append(json.loads((self.args.output_dir / 'provenance.json').read_bytes()))
        self.assertEqual(results[0], results[1])
        self.assertNotEqual(metadata[0].pop('analyzed_at'), metadata[1].pop('analyzed_at'))
        self.assertEqual(metadata[0], metadata[1])

    def test_failed_analysis_preserves_existing_aggregates_and_removes_temporary_evidence(self):
        self.args.output_dir.mkdir()
        original = self.args.output_dir / 'summary.json'
        original.write_text('previous result')
        with self.assertRaisesRegex(RuntimeError, 'analysis failed'):
            with study_output(self.args, 'languages') as working:
                self.generate_fixture(working, 'languages')
                raise RuntimeError('analysis failed')
        self.assertFalse(working.exists())
        self.assertEqual(original.read_text(), 'previous result')
        self.assertEqual(len(list(self.args.output_dir.iterdir())), 1)

    def test_rejects_response_bearing_output_directory_without_touching_it(self):
        self.args.output_dir.mkdir()
        existing = self.args.output_dir / 'evidence.jsonl.gz'
        existing.write_bytes(b'original')
        with self.assertRaisesRegex(ValueError, 'contains other files'):
            with study_output(self.args, 'languages'):
                self.fail('Must fail before analysis')
        self.assertEqual(existing.read_bytes(), b'original')

    def test_runtime_mode_keeps_evidence_and_adds_same_aggregate_provenance(self):
        self.args.aggregate_only = False
        with study_output(self.args, 'requirements') as working:
            self.assertEqual(working, self.args.output_dir)
            self.generate_fixture(working, 'requirements')
        self.assertTrue((working / 'evidence.jsonl.gz').exists())
        self.assertTrue((working / 'provenance.json').exists())
