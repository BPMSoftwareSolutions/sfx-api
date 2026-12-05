"""Release projection checks use synthetic install identities and never create acceptance evidence."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deploy/gke"))
import multilingual


class Projection(unittest.TestCase):
    def test_installs_limits_and_receipt_contracts(self):
        config = json.loads((ROOT / "sfx-api.config.json").read_bytes())
        profile = json.loads((ROOT / "contracts/sfx-api-hosted-csharp.v1.profile.json").read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "contracts").mkdir()
            settings = Path("authorities/host-bundle/capabilities/read-api-host-configuration.json")
            (root / settings).parent.mkdir(parents=True)
            (root / settings).write_bytes((ROOT / settings).read_bytes())
            for name, install in config["languages"].items():
                directory = root / "kernel" / install["installDigest"][7:]
                directory.mkdir(parents=True)
                manifest = dict(kernelLanguage=name, artifactDigest=install["installDigest"],
                                sdaRevision="a" * 40, rid="linux-x64")
                (directory / "kernel-install-manifest.json").write_text(json.dumps(manifest))
            discovery = multilingual.build(root, config, profile)
            raw = (root / "contracts/sfx-api-hosted.v2.profile.json").read_bytes()
            self.assertEqual(discovery["profileDigest"], "sha256:" + hashlib.sha256(raw).hexdigest())
            self.assertEqual(discovery["profileText"].encode(), raw)
            result = json.loads(raw)
            schema = json.loads((ROOT / "contracts/hosted-execution-profile.v2.schema.json").read_bytes())
            Draft202012Validator(schema).validate(result)
            self.assertEqual({x["language"] for x in result["runtime"]["languages"]}, {"csharp", "node", "python", "java"})
            self.assertEqual([x["checkId"] for x in result["acceptance"]["checks"]], ["T" + str(i) for i in range(1, 10)])
            expression = json.loads((ROOT / "providers/hosted/receipt-expression.json").read_bytes())
            multilingual.evaluator(expression, discovery)
            body = expression["else"]["else"]
            self.assertEqual(set(body["bindings"]["checks"]["fields"]), {"T" + str(i) for i in range(1, 10)})
            manifest["kernelLanguage"] = "other"
            (directory / "kernel-install-manifest.json").write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "manifest mismatch"):
                multilingual.build(root, config, profile)
