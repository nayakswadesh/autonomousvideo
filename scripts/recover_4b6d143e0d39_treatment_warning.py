"""Revalidate the untouched saved treatment after the warning-only validator change."""
import json
from pathlib import Path

from autonomous_studio.domain.models import State
from autonomous_studio.providers.longform import (
    StoryFirstTreatmentDraft, story_evidence_assignment_warning, treatment_spec,
)
from autonomous_studio.providers.openai import output_text
from autonomous_studio.storage.repository import digest
from autonomous_studio.workflow import Studio

ROOT = Path(__file__).resolve().parents[1]
KEY = '784148ec9eff698499697dcaea9a19dda8443a33888bb9ad9993bf155c3bcf06'


def main():
    studio = Studio(ROOT/'projects/live')
    with studio.repo.lock('4b6d143e0d39'):
        project = studio.repo.load('4b6d143e0d39')
        if project.version != 1 or project.state != State.LONGFORM_RESEARCHED or project.pending():
            raise ValueError('Project is no longer at the expected failed treatment stage')
        if not project.last_error or 'chosen story evidence must be assigned to a chapter' not in project.last_error:
            raise ValueError('Unexpected failure; no recovery applied')
        root = studio.repo.project_dir(project.id)
        response_path = root/'provider-cache'/f'{KEY}.json'
        rejection_path = response_path.with_name(f'{KEY}.rejected.json')
        raw = json.loads(response_path.read_text('utf-8'))
        rejection = json.loads(rejection_path.read_text('utf-8'))
        if rejection.get('response_id') != raw.get('id'):
            raise ValueError('Rejection does not match the saved response')
        before = digest(response_path)
        spec = treatment_spec(project.spec.brief,
            StoryFirstTreatmentDraft.model_validate_json(output_text(raw)),
            story_contract_version=project.spec.story_contract_version,
            plan=project.longform_research_plan)
        output = studio.repo.attempt_dir(project, 'treatment-warning-recovery')
        studio._json(project, output, 'original-rejection.json', rejection, 'original_provider_rejection')
        report = {'actor':'local-user','version':project.version,
                  'response_id':raw['id'],'response_sha256':before,
                  'cache_key':KEY,'warning':story_evidence_assignment_warning(spec),
                  'saved_response_unchanged':True,'additional_generation_calls':0,
                  'validation':'passed; cross-list mismatch is advisory',
                  'next_gate':'treatment'}
        studio._json(project, output, 'revalidation.json', report, 'treatment_revalidation')
        assert digest(response_path) == before
        # Preserve the original rejection above, and let normal provider-cache reuse
        # return this same response rather than dispatching another generation.
        rejection_path.unlink()
        project.last_error = project.last_error_code = None
        studio.repo.save(project, 'treatment_warning_recovery_requested', report)
        print(json.dumps({'project':project.id,'resume_queued':True,
                          'saved_response_reusable':True,'warning':report['warning'],
                          'approval':'not granted'}))


if __name__ == '__main__':
    main()
