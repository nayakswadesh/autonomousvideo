"""Project-local recovery of the saved Luna plan; no framework edits or API calls."""
import json
from pathlib import Path

from autonomous_studio.domain.models import AssetPlan, State
from autonomous_studio.providers.asset_planner import normalize_asset_plan, validate_asset_plan
from autonomous_studio.providers.openai import output_text
from autonomous_studio.storage.repository import digest
from autonomous_studio.workflow import Studio

ROOT = Path(__file__).resolve().parents[1]
PROJECT_ID = '22f7cb2d139a'


def main():
    studio = Studio(ROOT/'projects/live')
    with studio.repo.lock(PROJECT_ID):
        project = studio.repo.load(PROJECT_ID)
        if project.version != 2 or project.state != State.ASSETS_PREPARING:
            raise ValueError('Expected v2 at ASSETS_PREPARING; no recovery applied')
        if project.asset_plan is not None or project.image_requests or project.generated_visuals:
            raise ValueError('Plan already accepted or images dispatched; no recovery applied')
        studio._verify_script_approval(project)
        approved_spec = project.spec.model_dump(mode='json')
        approved_lock = studio._script_lock_payload(project)
        source = studio.repo.project_dir(PROJECT_ID)/(
            'artifacts/v002-assets_preparing-e474161b/asset-planner-attempt-2-provider-responses.json')
        source_hash = digest(source)
        traces = json.loads(source.read_text('utf-8'))
        response = traces[-1]['response']
        original = json.loads(output_text(response))
        repaired = json.loads(json.dumps(original))
        changes = []
        for look in repaired['display']:
            if look.get('image_ref') is not None:
                changes.append({'shot_id':look['shot_id'],
                                'before':look['image_ref'],'after':None})
            look['image_ref'] = None
        if len(changes) != 7:
            raise ValueError('Saved response differs from the reviewed seven-field recovery')
        for before, after in zip(original['display'], repaired['display']):
            assert {k:v for k,v in before.items() if k != 'image_ref'} == {
                k:v for k,v in after.items() if k != 'image_ref'}
        assert original['images'] == repaired['images']
        plan = validate_asset_plan(project, normalize_asset_plan(
            project, AssetPlan.model_validate(repaired)))
        assert project.spec.model_dump(mode='json') == approved_spec
        assert studio._script_lock_payload(project) == approved_lock
        assert digest(source) == source_hash
        report = {
            'version':2, 'actor':'local-operator',
            'reason':'User-approved local recovery: clear planner-owned image_ref values',
            'source_path':source.relative_to(studio.repo.project_dir(PROJECT_ID)).as_posix(),
            'source_sha256':source_hash, 'response_id':response['id'],
            'response_model':response['model'], 'changes':changes,
            'approved_script_and_spec_unchanged':True,
            'complete_asset_plan_validation_passed':True,
            'attempts_preserved':project.asset_plan_attempts,
            'additional_planning_calls':0,
        }
        output = studio.repo.attempt_dir(project, 'asset-ref-local-recovery')
        studio._json(project, output, 'local-recovery.json', report, 'local_asset_plan_recovery')
        studio._json(project, output, 'asset-plan.json', plan.model_dump(mode='json'), 'asset_plan')
        project.asset_plan = plan
        project.last_error = project.last_error_code = None
        studio.repo.save(project, 'asset_plan_locally_recovered', report)
        print(json.dumps({'project':PROJECT_ID,'version':project.version,
                          'cleared_fields':len(changes),'full_validation':'passed',
                          'script_lock':'unchanged','image_requests':project.image_requests,
                          'recovery_path':str(output),'state':project.state}))


if __name__ == '__main__':
    main()
