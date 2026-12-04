"""Release the database owner's own claims with a recorded outcome. Tokens are read locally and never printed.

Usage: python release_claims.py <canonical root> <claims json> <outcomes json>
outcomes json: {source_id: outcome}
"""
import json
import subprocess
import sys
from pathlib import Path

root, claims_file, outcomes_file = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
claims = json.loads(claims_file.read_text(encoding="utf8"))
outcomes = json.loads(outcomes_file.read_text(encoding="utf8"))
by_source = {c["source_id"]: c for c in claims}
missing = sorted(set(outcomes) - set(by_source))
if missing:
    raise SystemExit("No stored claim for: " + ", ".join(missing))
kept = []
for claim in claims:
    outcome = outcomes.get(claim["source_id"])
    if outcome is None:
        kept.append(claim)
        continue
    out = subprocess.run([sys.executable, "scripts/project_coordination.py", "release", "--token", claim["token"], "--outcome", outcome],
                         cwd=root, capture_output=True, text=True)
    if out.returncode != 0:
        print("FAILED", claim["source_id"], out.stderr.strip().splitlines()[-1][:160].replace(claim["token"], "<token>"))
        kept.append(claim)
        continue
    print("released", claim["source_id"], "|", outcome[:110])
claims_file.write_text(json.dumps(kept, indent=1) + "\n", encoding="utf8")
print(json.dumps({"released": len(claims) - len(kept), "still_held": [c["source_id"] for c in kept]}))
