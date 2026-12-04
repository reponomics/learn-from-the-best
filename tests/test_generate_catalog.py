import contextlib
import hashlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import generate_catalog as generator

FIXTURES = Path(__file__).parent / "fixtures/catalog-inputs"


class GenerateCatalogTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.source = self.root / "sources"
        shutil.copytree(FIXTURES, self.source)
        (self.source / "LICENSE").write_text("Synthetic license text for catalog tests.\n")
        self.manifest = {
            "repository": generator.UPSTREAM_URL, "revision": "a" * 40,
            "checked_at": "2026-12-01T12:00:00Z", "files": {},
        }
        self.update_manifest()

    def update_manifest(self):
        self.manifest["files"] = {name: hashlib.sha256((self.source / name).read_bytes()).hexdigest()
                                  for name in generator.SOURCE_FILES}
        (self.source / "source.json").write_bytes(generator.encoded(self.manifest))

    def change(self, name, before, after):
        path = self.source / name
        path.write_text(path.read_text().replace(before, after))
        self.update_manifest()

    def records(self):
        return json.loads(generator.catalog_content(self.source)["criteria.json"])["criteria"]

    def test_preserves_order_inheritance_aliases_and_requirement_flags(self):
        records = self.records()
        self.assertEqual([record["criterion_id"] for record in records[:2]], ["shared", "alpha"])
        shared = {record["level"]: record for record in records if record["criterion_id"] == "shared"}
        self.assertEqual(shared["passing"]["details"], shared["silver"]["details"])
        self.assertNotEqual(shared["gold"]["details"], shared["silver"]["details"])
        self.assertTrue(shared["passing"]["met_justification_required"])
        self.assertTrue(records[1]["na_allowed"])
        self.assertEqual(records[-3]["aliases"], ["OSPS-AC-01.01"])
        self.assertEqual(records[-3]["category"], "Access Control")
        self.assertEqual(records[-1]["status_field"], "osps_vm_03_01_status")
        self.assertNotIn("retired", [record["criterion_id"] for record in records])

    def test_source_metadata_ties_catalog_and_license_to_verified_inputs(self):
        content = generator.catalog_content(self.source)
        source = json.loads(content["source.json"])
        self.assertEqual(source["revision"], self.manifest["revision"])
        self.assertEqual(source["checked_at"], self.manifest["checked_at"])
        self.assertEqual(source["files"], self.manifest["files"])
        self.assertEqual(source["catalog_sha256"], hashlib.sha256(content["criteria.json"]).hexdigest())
        self.assertEqual(content["LICENSE.txt"], (self.source / "LICENSE").read_bytes())

    def test_rejects_tampered_or_empty_sources_before_generation(self):
        (self.source / "LICENSE").write_text("changed")
        with self.assertRaisesRegex(ValueError, "Source hash"):
            generator.catalog_content(self.source)
        (self.source / "LICENSE").write_text("")
        self.update_manifest()
        with self.assertRaisesRegex(ValueError, "empty source"):
            generator.catalog_content(self.source)

    def test_rejects_unexpected_source_manifest(self):
        for field, value in [("repository", "https://example.test"), ("revision", "main"), ("files", {})]:
            with self.subTest(field=field):
                manifest = {**self.manifest, field: value}
                (self.source / "source.json").write_bytes(generator.encoded(manifest))
                with self.assertRaises(ValueError):
                    generator.catalog_content(self.source)

    def test_rejects_malformed_yaml_and_non_mapping_inputs(self):
        for text in ["[unterminated", "[a, b]", "!!python/object:danger {}"]:
            with self.subTest(text=text):
                (self.source / generator.INPUTS[0]).write_text(text)
                self.update_manifest()
                with self.assertRaises(ValueError):
                    generator.catalog_content(self.source)

    def test_rejects_duplicate_ordered_map_keys(self):
        self.change(generator.INPUTS[0], "- alpha:", "- shared:")
        with self.assertRaisesRegex(ValueError, "ordered-map"):
            generator.catalog_content(self.source)

    def test_rejects_duplicate_criterion_across_categories(self):
        self.change(generator.INPUTS[0], "- '1':", "    Other:\n      General:\n        shared:\n          category: MUST\n- '1':")
        with self.assertRaisesRegex(ValueError, "duplicate criterion"):
            generator.catalog_content(self.source)

    def test_requires_supported_levels_and_nonempty_active_criteria(self):
        self.change(generator.INPUTS[1], "baseline-3:", "baseline-4:")
        with self.assertRaisesRegex(ValueError, "six supported"):
            generator.catalog_content(self.source)
        self.change(generator.INPUTS[1], "baseline-4:", "baseline-3:")
        self.change(generator.INPUTS[1], "original_id: OSPS-VM-03.01", "original_id: OSPS-VM-03.01\n        future: true")
        with self.assertRaisesRegex(ValueError, "No active criteria"):
            generator.catalog_content(self.source)

    def test_rejects_invalid_descriptions_guidance_aliases_and_flags(self):
        cases = [
            (generator.INPUTS[2], "Passing requirement.", "[]", "description"),
            (generator.INPUTS[2], "Guidance inherited by Silver.", "[]", "guidance"),
            (generator.INPUTS[1], "OSPS-AC-01.01", "[]", "alias"),
            (generator.INPUTS[0], "met_url_required: true", "met_url_required: 1", "flag"),
            (generator.INPUTS[0], "obsolete: true", "obsolete: 1", "lifecycle"),
        ]
        for path, before, after, message in cases:
            with self.subTest(message=message):
                self.change(path, before, after)
                with self.assertRaisesRegex(ValueError, message):
                    generator.catalog_content(self.source)
                self.change(path, after, before)

    def test_rejects_unknown_baseline_category(self):
        self.change(generator.INPUTS[1], "osps_ac_01_01", "osps_zz_01_01")
        self.change(generator.INPUTS[2], "osps_ac_01_01", "osps_zz_01_01")
        with self.assertRaisesRegex(ValueError, "Unknown Baseline category"):
            generator.catalog_content(self.source)

    def test_explicit_null_guidance_does_not_inherit_earlier_guidance(self):
        self.change(generator.INPUTS[2], "description: Silver requirement.", "description: Silver requirement.\n        details: null")
        silver = next(record for record in self.records() if record["level"] == "silver")
        self.assertIsNone(silver["details"])

    def test_cli_reproduces_outputs_and_check_does_not_rewrite(self):
        output = self.root / "catalog"
        args = ["--source-dir", str(self.source), "--output-dir", str(output)]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(generator.main([*args, "--check"]), 1)
            self.assertFalse(output.exists())
            self.assertEqual(generator.main(args), 0)
            self.assertEqual(generator.main([*args, "--check"]), 0)
            (output / "criteria.json").write_bytes(b"changed")
            self.assertEqual(generator.main([*args, "--check"]), 1)
            self.assertEqual((output / "criteria.json").read_bytes(), b"changed")


if __name__ == "__main__":
    unittest.main()
