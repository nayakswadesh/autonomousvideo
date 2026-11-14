"""Replace the two approved card-layout shots; preserve source audio and all other timing."""
import argparse
import asyncio
import json
import math
import shutil
from pathlib import Path

from PIL import ImageChops
from pydantic import TypeAdapter

from autonomous_studio.config import telegram_environment
from autonomous_studio.hitl.adapters import TelegramAdapter, review_message
from autonomous_studio.rendering import semantic_diagrams as s
from autonomous_studio.rendering.ffmpeg import FFmpeg
from autonomous_studio.rendering.longform_motion import _caption, _captions
from autonomous_studio.storage.repository import digest, write_json
from autonomous_studio.workflow import Studio

ROOT = Path(__file__).resolve().parents[1]
PROJECT_ID = 'ca1d2309560c'
PROJECT = ROOT/'projects/live'/PROJECT_ID
OUT = PROJECT/'artifacts/v001-adaptive-card-review-20261105'
MOVIE = OUT/'review.mp4'
SOURCE = PROJECT/'artifacts/v001-longform-review-371d7dd4/review.mp4'


def rebuild():
    from pilot_adaptive_longform_cards import render as approved_render
    if MOVIE.exists():
        raise ValueError('Review already exists; inspect QA and use --deliver instead of overwriting')
    before = digest(PROJECT/'project.json')
    contexts = json.loads((ROOT/'output/diagnostics/ca1d2309560c-text-boxes/frame-context.json').read_text('utf-8'))
    OUT.mkdir(parents=True, exist_ok=True)
    ff = FFmpeg()
    source_info = ff.inspect(SOURCE)
    pieces, ranges = [], []
    fps = 24
    previous = 0
    inputs = ['-i', SOURCE]
    token = s._STRICT_TEXT_FIT.set(True)
    try:
        for index, context in enumerate(contexts, 1):
            shot = context['shot']
            scene = TypeAdapter(s.Scene).validate_python(shot['scene'])
            captions = _captions(Path(context['plan']).parent/'captions.srt')
            s.validate_scene_layout(scene)
            for now in (0, context['time_in_shot'], scene.duration-.001):
                actual = s.render_frame(scene, now, size=(1920,1080), presentation='production')
                approved = approved_render(scene, now)[0]
                if ImageChops.difference(actual, approved).getbbox():
                    raise ValueError('Production layout differs from approved pilot')
            start = math.ceil(shot['start']*fps-1e-8)
            end = math.ceil(shot['end']*fps-1e-8)
            offset = round(context['chapter_start']*fps)
            global_start, global_end = offset+start, offset+end
            clip = OUT/f'{scene.id}.mp4'
            def frames():
                for frame_index in range(start,end):
                    now = frame_index/fps
                    image = s.render_frame(scene, now-shot['start'], size=(1920,1080), presentation='production')
                    subtitle = next((text for a,b,text in captions if a<=now<b), None)
                    if subtitle:
                        _caption(image, subtitle)
                    yield image
            ff.encode(frames(),1920,1080,fps,clip)
            print(f'Rendered production shot {scene.id}', flush=True)
            inputs += ['-i', clip]
            pieces += [f'[0:v]trim=start_frame={previous}:end_frame={global_start},setpts=PTS-STARTPTS[p{index}a]',
                       f'[{index}:v]setpts=PTS-STARTPTS[p{index}b]']
            ranges.append([global_start,global_end])
            previous = global_end
    finally:
        s._STRICT_TEXT_FIT.reset(token)
    pieces.append(f'[0:v]trim=start_frame={previous},setpts=PTS-STARTPTS[tail]')
    ordered = ''.join(f'[p{i}a][p{i}b]' for i in range(1,len(contexts)+1))+'[tail]'
    pieces.append(ordered+f'concat=n={len(contexts)*2+1}:v=1:a=0[v]')
    ff.run([*inputs,'-filter_complex',';'.join(pieces),'-map','[v]','-map','0:a:0',
            '-c:v','libx264','-threads','2','-preset','veryfast','-crf','21',
            '-pix_fmt','yuv420p','-c:a','copy','-map_metadata','-1','-movflags','+faststart',MOVIE],timeout=1200)
    qa = ff.inspect(MOVIE)
    assert qa['decodable'] and qa['has_audio'] and qa['has_video']
    assert (qa['width'],qa['height']) == (1920,1080)
    assert abs(qa['duration']-source_info['duration']) <= .1
    # Compare decoded audio: assembly must never alter narration or soundtrack.
    def audio_hash(path):
        return ff.run(['-i',path,'-map','0:a:0','-f','hash','-hash','sha256','-']).stdout.strip()
    assert audio_hash(MOVIE) == audio_hash(SOURCE)
    assert digest(PROJECT/'project.json') == before
    write_json(OUT/'qa.json',dict(video=qa,replaced_frame_ranges=ranges,
        approved_pilot_matches_production=True,audio_unchanged=True,
        source_sha256=digest(SOURCE),output_sha256=digest(MOVIE)))
    print(json.dumps(qa), flush=True)


async def deliver():
    qa = json.loads((OUT/'qa.json').read_text('utf-8'))
    assert qa['output_sha256'] == digest(MOVIE)
    studio = Studio(ROOT/'projects/live')
    project = studio.repo.load(PROJECT_ID)
    if not any(a.sha256 == qa['output_sha256'] for a in project.current_artifacts('prototype')):
        project = studio.adopt_longform_review_variant(PROJECT_ID, MOVIE.relative_to(PROJECT).as_posix())
    pending = project.pending()
    assert pending and pending.gate == 'prototype'
    adapter = TelegramAdapter(telegram_environment(), repo=studio.repo)
    message = review_message(project, pending)
    preview = project.current_artifacts('prototype')[-1]
    message.text = ('Updated frostbite review: the overflowing cards around 01:14 and 02:32 now wrap within consistent boxes. '
                    'Narration, soundtrack and reveal timing are unchanged. Please review before approving.')
    if MOVIE.stat().st_size > 49_000_000:
        local = PROJECT/f'review-video-v001-{preview.sha256[:8]}.mp4'
        if not local.exists():
            shutil.copyfile(MOVIE,local)
        assert digest(local) == preview.sha256
        message.text += f'\nVideo exceeds Telegram upload limit. Review the full-quality local file:\n{local}'
        message.media = []
    else:
        message.media = [preview]
    # Adapter's outbox is indexed by approval and item. Re-arm this pending review
    # once for the new artifact, retaining the same still-pending human decision.
    delivery_key = f'adaptive-card-review:{PROJECT_ID}:{preview.sha256}:delivered'
    if studio.repo.get_runtime(delivery_key):
        print('Updated review already delivered; no duplicate sent.')
        return
    bot = adapter.config.bot_token.get_secret_value().split(':',1)[0]
    for i in range(4):
        studio.repo.set_runtime(f'delivery:{bot}:{pending.id}:{i}',None)
    await adapter.send(message, OUT)
    studio.repo.set_runtime(delivery_key,True)
    print('Updated prototype sent through Telegram; approval remains pending.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--deliver',action='store_true')
    args = parser.parse_args()
    asyncio.run(deliver()) if args.deliver else rebuild()
