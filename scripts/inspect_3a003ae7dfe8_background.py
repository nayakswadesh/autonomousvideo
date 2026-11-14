"""One read-only status request; no project retry or provider-cache mutation."""
import asyncio
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

from autonomous_studio.config import Settings
from autonomous_studio.providers.http import HTTP
from autonomous_studio.providers.openai import output_text
from autonomous_studio.storage.repository import digest, write_json

ROOT = Path(__file__).resolve().parents[1]
RESPONSE_ID = 'resp_0c474848719b406e006af5b1c5e3cc87d2a883704ba3db1893'


async def main():
    project = ROOT/'projects/live/3a003ae7dfe8/project.json'
    before = digest(project)
    result = await HTTP().get_json(
        'https://api.openai.com/v1/responses/'+RESPONSE_ID,
        {'Authorization':'Bearer '+Settings.environment().require_key()},
        service='OpenAI',timeout=45,attempts=1)
    ist = timezone(timedelta(hours=5, minutes=30))
    summary = {
        'response_id':result.get('id'),'status':result.get('status'),
        'model':result.get('model'),'error':result.get('error'),
        'incomplete_details':result.get('incomplete_details'),
        'usage':result.get('usage'),
        'created_at_ist':datetime.fromtimestamp(result['created_at'],ist).isoformat() if result.get('created_at') else None,
        'completed_at_ist':datetime.fromtimestamp(result['completed_at'],ist).isoformat() if result.get('completed_at') else None,
        'checked_at_ist':datetime.now(ist).isoformat(),
        'output_characters':len(output_text(result)) if result.get('status')=='completed' else None,
        'project_resumed':False,'new_generation_requested':False,
    }
    folder = ROOT/'output/diagnostics/3a003ae7dfe8-background'
    folder.mkdir(parents=True,exist_ok=True)
    write_json(folder/'remote-status.json',result)
    write_json(folder/'summary.json',summary)
    assert digest(project)==before
    print(json.dumps(summary,ensure_ascii=True))


if __name__ == '__main__':
    asyncio.run(main())
