"""Deterministic whole-frame chapter allocation, independent of story generation."""

from math import floor, isfinite


def chapter_frame_durations(seconds: float, fps: int, weights: list[float]) -> list[float]:
    total = round(seconds * fps)
    if abs(total / fps - seconds) > 1e-5:
        raise ValueError("chapter timeline must contain a whole number of video frames")
    if not weights or any(not isfinite(w) or w <= 0 for w in weights):
        raise ValueError("chapter allocation needs positive finite narration weights")
    if total < len(weights):
        raise ValueError("chapter timeline needs at least one frame per chapter")
    # Reserve a frame per chapter, then apportion the remainder by narration weight.
    spare = total - len(weights)
    exact = [spare * weight / sum(weights) for weight in weights]
    portions = [floor(value) for value in exact]
    order = sorted(range(len(weights)), key=lambda i: exact[i] - portions[i], reverse=True)
    for index in order[: spare - sum(portions)]:
        portions[index] += 1
    return [(portion + 1) / fps for portion in portions]
