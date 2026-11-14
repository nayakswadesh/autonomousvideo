"""Read-only analysis of advisory visual-type audits, one current record per project."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "projects/live"
OUT = ROOT / "output/analysis/recent-30-shorts-visual-audits"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(f"file:{(LIVE / 'studio.sqlite3').as_posix()}?mode=ro", uri=True)
    projects = [json.loads(row[0]) for row in db.execute("SELECT body FROM projects")]
    db.close()
    projects = sorted((p for p in projects if p.get("pipeline") == "live"
                       and p["spec"].get("format", "vertical_short") != "long_form"
                       and "chapters" not in p["spec"]),
                      key=lambda p: (p["created_at"], p["id"]), reverse=True)[:30]
    rows, counts, projects_by_type, transitions = [], Counter(), defaultdict(set), Counter()
    for project in projects:
        spec = project["spec"]
        shots = spec.get("shots", [])
        reviews = spec.get("shot_type_reviews", [])
        version, source = project["version"], "SQLite current project spec"
        audit_artifacts = sorted((a for a in project["artifacts"]
                                  if a["role"] == "shot_type_review"),
                                 key=lambda a: (a["version"], a.get("created_at", "")), reverse=True)
        if not reviews and audit_artifacts:
            artifact = audit_artifacts[0]
            file = LIVE / project["id"] / artifact["path"]
            assert file.resolve().is_relative_to((LIVE / project["id"]).resolve())
            assert hashlib.sha256(file.read_bytes()).hexdigest() == artifact["sha256"]
            reviews = json.loads(file.read_text(encoding="utf-8"))
            version, source = artifact["version"], artifact["path"]
            story = file.parent / "story.json"
            if story.exists():
                shots = json.loads(story.read_text(encoding="utf-8")).get("shots", shots)
        by_id = {shot["id"]: shot for shot in shots}
        opportunities = []
        for review in reviews:
            counts[review["suggested_kind"]] += 1
            if review["suggested_kind"] == "keep_current":
                continue
            shot = by_id.get(review["shot_id"], {})
            entry = {**review, "current_kind": shot.get("kind"), "title": shot.get("title"),
                     "shot_type_reasoning": shot.get("shot_type_reasoning"),
                     "narration": " ".join(v["spoken_text"]
                                            for v in shot.get("voice_segments", []))}
            opportunities.append(entry)
            projects_by_type[review["suggested_kind"]].add(project["id"])
            transitions[(entry["current_kind"], review["suggested_kind"])] += 1
        rows.append({"id": project["id"], "topic": spec["brief"]["topic"],
                     "created_at": project["created_at"], "state": project["state"],
                     "project_version": project["version"], "audit_version": version,
                     "audit_source": source, "shot_count": len(shots), "audit_count": len(reviews),
                     "opportunities": opportunities, "reviews": reviews,
                     "shot_kinds": Counter(s["kind"] for s in shots)})
    summary = {
        "selection": "Latest 30 distinct live Shorts projects by creation time, newest first",
        "project_count": len(rows), "projects_with_audits": sum(bool(r["audit_count"]) for r in rows),
        "total_shots": sum(r["shot_count"] for r in rows), "audit_counts": dict(counts),
        "projects_by_type": {key: sorted(ids) for key, ids in projects_by_type.items()},
        "transitions": [{"current": old, "suggested": new, "count": count}
                        for (old, new), count in transitions.most_common()],
        "current_kinds": dict(sum((Counter(r["shot_kinds"]) for r in rows), Counter())),
        "projects_with_opportunities": sum(bool(r["opportunities"]) for r in rows),
    }
    (OUT / "projects.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=True, indent=2))
    for row in rows:
        print(json.dumps({key: row[key] for key in (
            "id", "topic", "state", "shot_count", "audit_count", "opportunities"
        )}, ensure_ascii=True))


if __name__ == "__main__":
    main()
