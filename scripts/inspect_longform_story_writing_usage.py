"""Offline token evidence for the whole-story writing proposal; no provider calls."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def response_payload(response):
    text = ''.join(content.get('text', '')
                   for item in response.get('output', [])
                   for content in item.get('content', [])
                   if content.get('type') == 'output_text')
    try:
        return json.loads(text), len(text)
    except ValueError:
        return {}, len(text)


def main():
    rows = []
    for path in (ROOT / 'projects/live').glob('*/project.json'):
        try:
            project = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        spec = project.get('spec', {})
        if not spec.get('chapters'):
            continue
        traces = [a for a in project.get('artifacts', [])
                  if a.get('role') == 'provider_usage'
                  and a.get('version') == project['version']
                  and a.get('path', '').endswith('longform-script-provider-responses.json')]
        writing, audits, seen = [], [], set()
        for artifact in traces:
            trace_path = path.parent / artifact['path']
            if not trace_path.is_file():
                continue
            for item in json.loads(trace_path.read_text(encoding='utf-8')):
                response = item.get('response', {})
                if not response.get('id') or response['id'] in seen:
                    continue
                seen.add(response['id'])
                payload, characters = response_payload(response)
                usage = response.get('usage') or {}
                row = {'response_id': response['id'], 'model': item.get('requested_model'),
                       'chapter_id': payload.get('chapter_id'),
                       'input_tokens': usage.get('input_tokens', 0),
                       'cached_input_tokens': (usage.get('input_tokens_details') or {}).get('cached_tokens', 0),
                       'output_tokens': usage.get('output_tokens', 0),
                       'reasoning_tokens': (usage.get('output_tokens_details') or {}).get('reasoning_tokens', 0),
                       'response_characters': characters, 'cache_hit': item.get('cache_hit', False),
                       'artifact': str(trace_path.relative_to(ROOT))}
                if 'chapter_id' in payload and 'narration_blocks' in payload:
                    writing.append(row)
                elif 'issues' in payload and 'passed' in payload:
                    audits.append(row)
        def totals(items):
            if not items:
                return None
            return {key: sum(r[key] for r in items) for key in
                    ('input_tokens', 'cached_input_tokens', 'output_tokens', 'reasoning_tokens', 'response_characters')}
        rows.append({'project_id': project['id'], 'version': project['version'],
                     'created_at': project.get('created_at'), 'title': spec['brief'].get('title'),
                     'chapter_count': len(spec['chapters']),
                     'script_words': sum(len(b['text'].split()) for c in spec['chapters']
                                         for b in c.get('narration_blocks', [])),
                     'writing_requests': writing, 'writing_totals': totals(writing),
                     'writing_receipts_available': bool(writing),
                     'audit_requests': audits, 'audit_totals': totals(audits),
                     'coverage_note': 'Current-version saved script-stage receipts only; not lifetime spend or a one-call prediction.'})
    rows.sort(key=lambda row: row.get('created_at') or '', reverse=True)
    report = {'provider_calls_made': 0, 'projects': rows}
    output = ROOT / 'docs/evidence/whole-story-writing-usage-20261114.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps([{k: r[k] for k in ('project_id', 'version', 'chapter_count', 'script_words', 'writing_totals', 'audit_totals')}
                      for r in rows], indent=2))


if __name__ == '__main__':
    main()
