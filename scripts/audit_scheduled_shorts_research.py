"""Read-only comparison of cached Shorts research requests; makes no API calls."""

import asyncio
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from autonomous_studio.domain.models import Brief
from autonomous_studio.providers.openai import OpenAIResearch

PROJECTS = {
    "f6433923316b": "Peregrine falcon",
    "99a941f3caca": "Beetle diversity",
    "596b53b8ac86": "Inland taipan",
    "77f45ea42919": "Goiania disaster",
    "890840d02992": "Palmaris longus",
    "8f6651918976": "Parker Solar Probe",
    "479ff5db42c6": "Oculudentavis",
}


class Captured(Exception):
    pass


class CaptureClient:
    settings = SimpleNamespace(research_model="gpt-6-luna")
    trace = []

    async def response(self, model, prompt, **kwargs):
        self.prompt = prompt
        raise Captured


async def main():
    for project_id, label in PROJECTS.items():
        root = Path("projects/live") / project_id
        project = json.loads((root / "project.json").read_text("utf-8"))
        brief_path = next(root.glob("artifacts/v001-brief-*/brief.json"))
        brief = Brief.model_validate_json(brief_path.read_text("utf-8"))
        capture = CaptureClient()
        try:
            await OpenAIResearch(capture).research(brief)
        except Captured:
            pass
        start = capture.prompt.index("Investigate what makes the topic worth understanding")
        end = capture.prompt.index("For rankings define a defensible metric")
        prompts = {
            "current_story_aware": capture.prompt,
            "prior_evidence_only": capture.prompt[:start] + capture.prompt[end:],
        }
        matches = []
        for name, prompt in prompts.items():
            for limit in (10000, 20000):
                payload = {
                    "model": "gpt-6-luna", "input": prompt, "store": False,
                    "max_output_tokens": limit, "reasoning": {"effort": "medium"},
                    "tools": [{"type": "web_search"}], "tool_choice": "required",
                    "max_tool_calls": 6, "include": ["web_search_call.action.sources"],
                }
                key = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
                file = root / "provider-cache" / f"{key}.json"
                if file.is_file():
                    matches.append({"contract": name, "cache_file": file.name,
                                    "created_at": json.loads(file.read_text("utf-8")).get("created_at")})
        narratives = []
        for file in root.glob("provider-cache/*.validated-narrative.json"):
            value = json.loads(file.read_text("utf-8"))
            narratives.append({"validated_at": value.get("validated_at"),
                               "hook": value.get("narrative", {}).get("hook"),
                               "file": file.name})
        print(json.dumps({"project_id": project_id, "label": label,
                          "research_matches": matches, "narratives": narratives,
                          "current_hook": project["spec"]["brief"]["hook"]}, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
