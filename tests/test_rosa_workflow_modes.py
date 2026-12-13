"""Validate Rosa trigger routing without starting GitHub Actions or publishing."""
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
import re

import rosa_queue

try:
    import yaml
except ImportError:
    yaml = None


class ReserveToggle(unittest.TestCase):
    def test_disabled_queue_does_not_query_or_stage(self):
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "ROSA_RESERVE_ENABLED": "0"}):
            with patch.object(rosa_queue, "_gh") as gh:
                self.assertEqual(rosa_queue.queued("short", []), [])
                self.assertEqual(rosa_queue.queued("long", []), [])
                gh.assert_not_called()
            with self.assertRaisesRegex(RuntimeError, "dinonaktifkan"):
                rosa_queue.stage("long", Path("never-opened"), {})


@unittest.skipUnless(yaml, "Install PyYAML to test workflow routing.")
class WorkflowModes(unittest.TestCase):
    def load(self, name):
        path = Path(__file__).resolve().parents[1] / ".github" / "workflows" / name
        return yaml.load(path.read_text(), Loader=yaml.BaseLoader)

    def simulate(self, workflow, event, hour=12, minute=0, **overrides):
        build_job = workflow["jobs"]["post" if "post" in workflow["jobs"] else "yt-long"]
        body = next(step["run"] for step in build_job["steps"]
                    if str(step.get("id") or "") == "production")
        values = {"github.event_name": event, "inputs.dry_run": "false",
                  "inputs.backfill": "false", "inputs.force": "false", "inputs.topic": ""}
        values.update(overrides)
        script = re.sub(r"\$\{\{\s*([^}]+?)\s*}}", lambda m: values[m.group(1)], body)
        prefix = '''
git() { true; }
date(){ if [ "$1" = "+%H" ]; then printf '%02d' "$HOUR"; else printf '%02d' "$MINUTE"; fi; }
python() { echo TEST-PYTHON "$@"; }
'''
        line = subprocess.run(["bash", "-c", prefix+script], capture_output=True, check=True, text=True,
                              env=dict(os.environ, HOUR=str(hour), MINUTE=str(minute))).stdout
        return [item for item in line.splitlines() if item.startswith("TEST-PYTHON ")]

    def test_short_only_has_regular_schedules(self):
        w = self.load("post.yml")
        self.assertEqual([r["cron"] for r in w["on"]["schedule"]],
                         ["43 22 * * *", "43 11 * * *", "13 1 * * *", "13 14 * * *"])
        self.assertNotIn("push", w["on"])
        self.assertEqual(w["env"]["ROSA_RESERVE_ENABLED"], "0")
        self.assertEqual(self.simulate(w, "schedule"), ["TEST-PYTHON post_one.py"])
        self.assertEqual(self.simulate(w, "repository_dispatch", hour=8), ["TEST-PYTHON post_one.py"])
        self.assertEqual(self.simulate(w, "repository_dispatch", hour=12), [])
        self.assertEqual(self.simulate(w, "workflow_dispatch", **{"inputs.dry_run":"true"}),
                         ["TEST-PYTHON post_one.py --dry-run"])

    def test_long_only_has_regular_schedules(self):
        w = self.load("yt_long.yml")
        self.assertEqual([r["cron"] for r in w["on"]["schedule"]], ["15 21 * * *", "20 9 * * *"])
        self.assertNotIn("push", w["on"])
        self.assertEqual(w["env"]["ROSA_RESERVE_ENABLED"], "0")
        self.assertEqual(self.simulate(w, "schedule"), ["TEST-PYTHON yt_long.py"])
        self.assertEqual(self.simulate(w, "repository_dispatch", hour=8), ["TEST-PYTHON yt_long.py"])
        self.assertEqual(self.simulate(w, "repository_dispatch", hour=0), [])
        self.assertEqual(self.simulate(w, "workflow_dispatch", **{"inputs.dry_run":"true"}),
                         ["TEST-PYTHON yt_long.py --dry-run"])


if __name__ == "__main__":
    unittest.main()
