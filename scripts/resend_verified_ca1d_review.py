"""Explicit one-time resend, run only with the Telegram worker paused."""
import asyncio
from pathlib import Path

from autonomous_studio.config import telegram_environment
from autonomous_studio.hitl.adapters import TelegramAdapter, review_message
from autonomous_studio.storage.repository import digest
from autonomous_studio.workflow import Studio

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = '11ffc55b9e4f64aeb6bbe5ba44bbc0bb36695e19a5e099d71d7b765b484f9fc3'


async def main():
    studio = Studio(ROOT/'projects/live')
    project = studio.repo.load('ca1d2309560c')
    approval = project.pending()
    if not approval or approval.gate != 'prototype':
        raise ValueError('Expected a pending prototype review; nothing sent')
    video = project.current_artifacts('prototype')[-1]
    path = studio.repo.verify(project, video)
    if video.sha256 != EXPECTED or digest(path) != EXPECTED:
        raise ValueError('Latest prototype differs from the verified corrected cut')
    adapter = TelegramAdapter(telegram_environment(), repo=studio.repo)
    key = f'explicit-verified-resend:{project.id}:{EXPECTED}:20261105'
    receipt = studio.repo.get_runtime(key, {})
    if receipt.get('started') and not receipt.get('video_message_id'):
        raise ValueError('Previous upload outcome is ambiguous; inspect Telegram before retrying')
    if not receipt.get('video_message_id'):
        receipt['started'] = True
        studio.repo.set_runtime(key, receipt)
        result = await adapter.upload('sendVideo', path,
            'CORRECTED VIDEO TO REVIEW — ca1d2309560c\n'
            'Wrapped cards at 01:14 and 02:32. File ID: 11ffc55b. '
            'Use the approval controls immediately following this video.')
        receipt['video_message_id'] = result['message_id']
        studio.repo.set_runtime(key, receipt)
    if not receipt.get('buttons_message_id'):
        # Recheck the pending human decision before attaching controls.
        latest = studio.repo.load(project.id)
        if not latest.pending() or latest.pending().id != approval.id:
            raise ValueError('Review decision changed during upload; no stale controls sent')
        message = review_message(latest, latest.pending())
        markup = adapter.payloads(message)[0]['reply_markup']
        result = await adapter.text(
            'Approve the CORRECTED video immediately above (file ID 11ffc55b).\n'
            'ca1d2309560c / v1 / prototype\n'
            'Approval will move this exact cut to YouTube publication-package preparation '
            'and publication review. It does not upload or publish the video.',
            reply_markup=markup)
        receipt['buttons_message_id'] = result['message_id']
        studio.repo.set_runtime(key, receipt)
    with studio.repo.lock(project.id):
        latest = studio.repo.load(project.id)
        studio.repo.save(latest, 'verified_review_explicitly_resent', {
            'artifact_id': video.id, 'sha256': EXPECTED,
            'approval_id': approval.id, **receipt,
            'decision': 'pending', 'publication_requested_after_approval': True,
        })
    # The normal worker must not resend the same review after restart.
    bot = adapter.config.bot_token.get_secret_value().split(':',1)[0]
    for index, message_id in enumerate((receipt['video_message_id'],
                                        receipt['video_message_id'],
                                        receipt['buttons_message_id'])):
        studio.repo.set_runtime(f'delivery:{bot}:{approval.id}:{index}',message_id)
    print({'video_message_id':receipt['video_message_id'],
           'buttons_message_id':receipt['buttons_message_id'],
           'sha256':EXPECTED,'approval':'pending'})


if __name__ == '__main__':
    asyncio.run(main())
