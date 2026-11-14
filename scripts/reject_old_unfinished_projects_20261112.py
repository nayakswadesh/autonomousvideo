"""User-authorized cancellation of pre-today unfinished projects, even with missing files.

This is a one-time metadata operation, not a relaxation of approval verification.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from autonomous_studio.domain.models import Feedback, State, now
from autonomous_studio.storage.repository import Repository, write_json

ROOT = Path(__file__).resolve().parents[1]
CUTOFF = datetime(2026, 11, 12, tzinfo=timezone(timedelta(hours=5, minutes=30)))
REASON = ('User requested rejection of all unfinished projects initiated through '
          '11 November 2026 IST. Some old project folders were intentionally deleted. '
          'No missing artifacts were recreated or approved.')


def main():
    repo = Repository(ROOT/'projects/live')
    projects = repo.all_projects()
    targets = [p for p in projects if datetime.fromisoformat(p.created_at) < CUTOFF
               and p.state not in (State.COMPLETED, State.REJECTED)]
    output = ROOT/'output/maintenance/reject-old-projects-20261112'
    output.mkdir(parents=True, exist_ok=True)
    backup = output/'before.json'
    if backup.exists():
        raise ValueError('Prior bulk-rejection backup exists; inspect it before rerunning')
    write_json(backup, {'cutoff_ist':CUTOFF.isoformat(), 'reason':REASON,
                       'projects':[p.model_dump(mode='json') for p in targets]})
    target_ids = {p.id for p in targets}
    untouched = {p.id:p.model_dump(mode='json') for p in projects if p.id not in target_ids}
    results = []
    for target in targets:
        folder_existed = repo.project_dir(target.id).exists()
        with repo.lock(target.id):
            project = repo.load(target.id)
            if project.revision != target.revision or project.state != target.state:
                raise ValueError(f'{target.id} changed since inventory; stopping')
            previous_state = project.state
            pending = [a for a in project.approvals if a.decision == 'pending']
            for approval in pending:
                approval.decision = 'reject'
                approval.actor = 'local-user'
                approval.message = REASON
                approval.decided_at = now()
                project.feedback.append(Feedback(
                    gate=approval.gate, decision='reject', message=REASON,
                    actor='local-user', version=approval.version,
                    approval_id=approval.id, artifact_ids=approval.artifact_ids))
            if not pending:
                project.feedback.append(Feedback(
                    gate=None, decision='reject', message=REASON, actor='local-user',
                    version=project.version, approval_id=None, artifact_ids=[]))
            old_error = project.last_error
            project.state = State.REJECTED
            project.last_error = project.last_error_code = None
            event = {'actor':'local-user','from':previous_state,'to':State.REJECTED,
                     'version':project.version,'cutoff_ist':CUTOFF.isoformat(),
                     'reason':REASON,'rejected_approval_ids':[a.id for a in pending],
                     'previous_error':old_error,'project_folder_was_missing':not folder_existed,
                     'artifact_verification':'not required for user cancellation',
                     'backup':str(backup)}
            repo.save(project,'old_project_rejected_by_user',event)
            results.append({'id':project.id, 'from':previous_state, 'to':project.state,
                            'version':project.version,'pending_reviews_rejected':len(pending),
                            'folder_was_missing':not folder_existed})
    after = {p.id:p for p in repo.all_projects()}
    assert all(after[i].state == State.REJECTED and after[i].pending() is None for i in target_ids)
    assert all(after[i].model_dump(mode='json') == value for i,value in untouched.items())
    remaining = [p.id for p in after.values() if datetime.fromisoformat(p.created_at)<CUTOFF
                 and p.state not in (State.COMPLETED,State.REJECTED)]
    assert not remaining
    report = {'cutoff_ist':CUTOFF.isoformat(),'rejected_count':len(results),
              'results':results,'completed_and_today_projects_unchanged':True,
              'older_unfinished_remaining':remaining,'framework_changed':False}
    write_json(output/'result.json',report)
    print(json.dumps(report,ensure_ascii=True,indent=2))


if __name__ == '__main__':
    main()
