"""One read-only provider status retrieval; never resumes the live project."""
import asyncio
import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone, timedelta

from autonomous_studio.config import Settings
from autonomous_studio.providers.http import HTTP
from autonomous_studio.storage.repository import digest, write_json

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "projects/live/ca1d2309560c"
OUT = ROOT / "output/diagnostics/ca1d2309560c-background"
RESPONSE = "resp_0473f66e8d10773e006aeafbbb545487d2a6522a5769ccabd1"


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    before = digest(PROJECT / "project.json")
    with sqlite3.connect(f"file:{(ROOT/'projects/live/studio.sqlite3').as_posix()}?mode=ro", uri=True) as db:
        events = [dict(timestamp=t, kind=k, payload=json.loads(p)) for t,k,p in db.execute(
            "SELECT timestamp,kind,payload FROM events WHERE project_id=? ORDER BY sequence",
            ("ca1d2309560c",))]
    write_json(OUT / "events.json", events)
    settings = Settings.environment()
    response = await HTTP().get_json(
        "https://api.openai.com/v1/responses/"+RESPONSE,
        {"Authorization": "Bearer "+settings.require_key()},
        service="OpenAI", timeout=45, attempts=1)
    write_json(OUT / "remote-status-response.json", response)
    output = []
    for item in response.get("output", []):
        for content in item.get("content", []):
            if content.get("type") == "output_text":
                output.append(content["text"])
    ist = timezone(timedelta(hours=5, minutes=30))
    summary = dict(response_id=response.get("id"), status=response.get("status"),
                   model=response.get("model"), error=response.get("error"),
                   incomplete_details=response.get("incomplete_details"), usage=response.get("usage"),
                   output_characters=sum(map(len, output)), checked_at=datetime.now(timezone.utc).isoformat(),
                   timestamps={key:datetime.fromtimestamp(response[key], ist).isoformat()
                               for key in ("created_at", "completed_at") if response.get(key)},
                   project_resumed=False, new_generation_requested=False)
    write_json(OUT / "summary.json", summary)
    assert digest(PROJECT / "project.json") == before
    print(json.dumps(summary, ensure_ascii=True))
    print(json.dumps([e for e in events if e["kind"] in {"state_changed","run_failed","error","provider_timeout"}],ensure_ascii=True))


if __name__ == "__main__":
    asyncio.run(main())
