"""Resume archival discovery after source/preview validation fixes, retaining cached plans."""
import json
from pathlib import Path

from autonomous_studio.domain.models import State
from autonomous_studio.providers.longform_visuals import (
    ChapterVisualSelection, bind_approved_image_speech,
)
from autonomous_studio.providers.openai import output_text
from autonomous_studio.storage.repository import digest
from autonomous_studio.workflow import Studio

ROOT = Path(__file__).resolve().parents[1]


def main():
    studio = Studio(ROOT/'projects/live')
    with studio.repo.lock('4b6d143e0d39'):
        project = studio.repo.load('4b6d143e0d39')
        if project.version != 1 or project.state != State.LONGFORM_VISUAL_PLANNING or project.pending():
            raise ValueError('Project changed from the reviewed failure; nothing resumed')
        if project.last_error != 'ch2-beat6_image: archival candidate visual review failed (ValueError)':
            raise ValueError('Unexpected failure; inspect before resuming')
        original_spec = project.spec.model_dump(mode='json')
        root = studio.repo.project_dir(project.id)
        diagnostic = root/'artifacts/v001-failure-diagnostic-127e018f/provider-failure.json'
        data = json.loads(diagnostic.read_text('utf-8'))
        validated, evidence = [], []
        for record in data['requests']:
            chapter_id = record.get('chapter_id')
            if not chapter_id:
                continue
            cache = Path(record['cache_path']).resolve()
            if not cache.is_relative_to((root/'provider-cache').resolve()):
                raise ValueError('Unexpected cached-response path')
            if cache.with_name(cache.stem+'.rejected.json').exists():
                raise ValueError('A cached planning response is still rejected; inspect it')
            raw = json.loads(cache.read_text('utf-8'))
            payload = json.loads(output_text(raw))
            evidence.append({'chapter_id':chapter_id,'path':cache.relative_to(root).as_posix(),
                             'sha256':digest(cache),'response_id':raw['id']})
            if 'style_direction' in payload:
                chapter = next(ch for ch in project.spec.chapters if ch.id == chapter_id)
                ChapterVisualSelection.model_validate(bind_approved_image_speech(chapter,payload))
                validated.append(chapter_id)
        if set(validated) != {chapter.id for chapter in project.spec.chapters}:
            raise ValueError('Saved selection responses do not cover all approved chapters')
        assert project.spec.model_dump(mode='json') == original_spec
        report = {'actor':'local-user','version':project.version,
                  'previous_error':project.last_error,
                  'previous_attempts':project.longform_visual_plan_attempts,
                  'validated_chapters':validated,'cached_planning_responses':evidence,
                  'approved_spec_unchanged':True,'additional_recovery_model_calls':0,
                  'retry_policy_limits_unchanged':True,
                  'fix':'bounded original for small preview; reject unusable candidates without aborting discovery'}
        output = studio.repo.attempt_dir(project,'archival-review-recovery')
        studio._json(project,output,'revalidation.json',report,'archival_review_revalidation')
        project.longform_visual_plan_attempts = 0
        project.last_error = project.last_error_code = None
        studio.repo.save(project,'archival_candidate_validation_recovery_requested',report)
        print(json.dumps({'project':project.id,'resume_queued':True,
                          'cached_chapters':validated,'next_gate':'visual_plan',
                          'approval':'not granted'}))


if __name__ == '__main__':
    main()
