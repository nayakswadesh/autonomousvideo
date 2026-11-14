"""User-authorized replacement of one stalled background job; no prompt changes."""
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

from autonomous_studio.config import Settings
from autonomous_studio.domain.models import State
from autonomous_studio.providers.http import HTTP
from autonomous_studio.workflow import Studio

ROOT = Path(__file__).resolve().parents[1]
PROJECT = '4b6d143e0d39'
RESPONSE = 'resp_092e6a18a3505a1e006af7ea60aff887d2854f6ce6f68846d7'
KEY = '1dde39229572ff8bfd14ced278215dfcf50ac984239eb3205f72316301567092'


async def main():
    studio = Studio(ROOT / 'projects/live')
    cache = studio.repo.project_dir(PROJECT) / 'provider-cache'
    job_path = cache / f'{KEY}.background-1.job.json'
    terminal_path = cache / f'{KEY}.background-1.response.json'
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    evidence = ROOT / 'output/diagnostics' / f'{PROJECT}-replace-background-{stamp}'
    evidence.mkdir(parents=True, exist_ok=False)
    with studio.repo.lock(PROJECT):
        project = studio.repo.load(PROJECT)
        if (project.version != 1 or project.state != State.LONGFORM_SEMANTIC_PLANNING
                or project.pending() or project.last_error_code != 'provider_timeout'
                or RESPONSE not in (project.last_error or '')):
            raise ValueError('Project no longer matches reviewed timeout; nothing changed')
        job = json.loads(job_path.read_text(encoding='utf-8'))
        if job.get('response_id') != RESPONSE:
            raise ValueError('Saved request changed; nothing cancelled')
        (evidence / 'project-before.json').write_text(project.model_dump_json(indent=2), encoding='utf-8')
        (evidence / 'job-before.json').write_text(job_path.read_text(encoding='utf-8'), encoding='utf-8')
        http = HTTP()
        headers = {'Authorization': 'Bearer ' + Settings.environment().require_key()}
        url = f'https://api.openai.com/v1/responses/{RESPONSE}'
        response = await http.get_json(url, headers, service='OpenAI', timeout=45, attempts=1)
        (evidence / 'remote-before.json').write_text(json.dumps(response, indent=2), encoding='utf-8')
        initial_status = response.get('status')
        if initial_status in {'queued', 'in_progress'}:
            response = await http.json(url + '/cancel', {}, headers, service='OpenAI', timeout=45, attempts=1)
            (evidence / 'cancel-response.json').write_text(json.dumps(response, indent=2), encoding='utf-8')
        if response.get('id') != RESPONSE or response.get('status') not in {'cancelled', 'completed'}:
            raise ValueError('Cancellation not confirmed; no local reset or resubmission performed')
        terminal_path.write_text(json.dumps(response, indent=2), encoding='utf-8')
        job.update(status=response['status'], last_checked_at=datetime.now(timezone.utc).isoformat())
        job_path.write_text(json.dumps(job, indent=2), encoding='utf-8')
        report = {'response_id': RESPONSE, 'previous_status': initial_status,
                  'confirmed_status': response['status'], 'model': response.get('model'),
                  'action': 'reuse completed response' if response['status'] == 'completed' else 'replace cancelled request on resume',
                  'evidence': str(evidence), 'approved_decisions_unchanged': True}
        studio.repo.save(project, 'background_response_replacement_confirmed', report)
    studio.request_retry(PROJECT, version=1)
    report['resume_queued'] = True
    (evidence / 'summary.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))


if __name__ == '__main__':
    asyncio.run(main())
