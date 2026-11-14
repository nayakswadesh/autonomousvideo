"""Requeue unchanged cached visual output after trailing-blank normalization."""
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
KEY = 'f1f2dacec05acb078356e04aedd91fbac0139be316cd996c9e9b871beb3f2c4c'


def main():
    studio = Studio(ROOT/'projects/live')
    with studio.repo.lock('4b6d143e0d39'):
        project = studio.repo.load('4b6d143e0d39')
        if project.version != 1 or project.state != State.LONGFORM_VISUAL_PLANNING or project.pending():
            raise ValueError('Project no longer at the expected failed visual stage')
        if not project.last_error or 'screen blueprint must describe every approved reveal exactly once' not in project.last_error:
            raise ValueError('Unexpected failure; no recovery applied')
        root = studio.repo.project_dir(project.id)
        source = root/'provider-cache'/f'{KEY}.json'
        rejected = source.with_name(f'{KEY}.rejected.json')
        raw = json.loads(source.read_text('utf-8'))
        rejection = json.loads(rejected.read_text('utf-8'))
        if raw['id'] != rejection.get('response_id'):
            raise ValueError('Rejection receipt differs from saved response')
        before = digest(source)
        chapter = next(ch for ch in project.spec.chapters if ch.id == 'chapter_1')
        payload = bind_approved_image_speech(chapter, json.loads(output_text(raw)))
        selection = ChapterVisualSelection.model_validate(payload)
        result = selection.beats[3]
        assert result.id == 'ch1-beat4' and len(result.screen_blueprint.supporting_copy) == 2
        report = {'actor':'local-user','version':project.version,
                  'response_id':raw['id'],'response_sha256':before,'cache_key':KEY,
                  'beat_id':result.id,'normalization':'remove only surplus trailing blank supporting text',
                  'support_entries_before':3,'support_entries_after':2,
                  'chapter_selection_validation':'passed','saved_response_unchanged':True,
                  'previous_visual_plan_attempts':project.longform_visual_plan_attempts,
                  'retry_policy_limits_unchanged':True,'additional_recovery_model_calls':0}
        output = studio.repo.attempt_dir(project,'blank-support-recovery')
        studio._json(project,output,'original-rejection.json',rejection,'original_visual_rejection')
        studio._json(project,output,'revalidation.json',report,'visual_selection_revalidation')
        assert digest(source) == before
        rejected.unlink()
        project.longform_visual_plan_attempts = 0
        project.last_error = project.last_error_code = None
        studio.repo.save(project,'blank_support_normalization_recovery_requested',report)
        print(json.dumps({'project':project.id,'resume_queued':True,
                          'saved_chapter_response_reusable':True,'version':project.version,
                          'next_gate':'visual_plan','approval':'not granted'}))


if __name__ == '__main__':
    main()
