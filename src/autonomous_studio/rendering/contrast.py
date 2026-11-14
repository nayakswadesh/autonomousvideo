"""Conservative, local text-contrast screening for moving editorial artwork."""

from PIL import Image, ImageColor

TEXT_CONTRAST_TARGET = 4.5
TEXT_CONTRAST_COMPARISON_DECIMALS = 1
BACKING_COLORS = ((13, 20, 28), (247, 245, 240))
HEADING_COLORS = ("#f0efe8", "#101923")


def text_contrast_passes(estimate):
    """Allow the agreed one-decimal tolerance at the final validation gate.

    Backing selection still aims for the unrounded target. Do not round stored
    measurements: the tolerance applies only to the pass/fail comparison.
    """
    return round(estimate, TEXT_CONTRAST_COMPARISON_DECIMALS) >= TEXT_CONTRAST_TARGET


def luminance(rgb):
    channels = [value / 255 for value in rgb]
    linear = [
        value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    ]
    return sum(
        weight * value for weight, value in zip((0.2126, 0.7152, 0.0722), linear, strict=True)
    )


def contrast_ratio(first, second):
    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _percentile(histogram, fraction):
    target = sum(histogram) * fraction
    count = 0
    for value, frequency in enumerate(histogram):
        count += frequency
        if count >= target:
            return value
    return 255


def local_backing(image: Image.Image, rect, text_color, *, target=TEXT_CONTRAST_TARGET):
    """Return minimum dark backing alpha and estimated worst text contrast.

    The 5th and 95th brightness percentiles limit sensitivity to isolated pixels.
    This is a screening estimate, not a per-glyph WCAG certification.
    """
    histogram = image.crop(rect).convert("L").histogram()
    brightness = (_percentile(histogram, 0.05), _percentile(histogram, 0.95))
    color = ImageColor.getrgb(text_color) if isinstance(text_color, str) else text_color
    choices = []
    for backing in BACKING_COLORS:
        for alpha in (*range(0, 256, 8), 255):
            samples = [
                tuple(
                    round(value * (1 - alpha / 255) + base * alpha / 255)
                    for value, base in zip((level,) * 3, backing, strict=True)
                )
                for level in brightness
            ]
            ratio = min(contrast_ratio(color, sample) for sample in samples)
            if ratio >= target:
                choices.append((alpha, ratio, backing))
                break
    if not choices:
        raise ValueError("text color cannot meet contrast target with a local backing")
    return min(choices, key=lambda choice: choice[0])


def displayed_contrast(image, text_color):
    """Screen the actual composited background, without assuming further protection."""
    histogram = image.convert("L").histogram()
    color = ImageColor.getrgb(text_color) if isinstance(text_color, str) else text_color
    return min(contrast_ratio(color, (level,) * 3) for level in (
        _percentile(histogram, 0.05), _percentile(histogram, 0.95)
    ))


class HeadingContrastPolicy:
    """One fill/backing per heading across sampled camera positions; no frame flicker."""

    def __init__(self):
        self.samples = {}
        self.choices = {}

    def colour(self, value, original):
        return self.choices.get(value, {}).get("colour", original)

    def treatments(self, value, bounds, background, layer, colour):
        crops = [Image.alpha_composite(background.crop(box).convert("RGBA"),
                                       layer.crop(box)).convert("RGB") for box in bounds]
        if value not in self.choices:
            self.samples.setdefault(value, []).extend(crops)
            return [(box, *local_backing(crop, (0, 0, *crop.size), colour))
                    for box, crop in zip(bounds, crops, strict=True)]
        choice = self.choices[value]
        results = []
        for box, crop in zip(bounds, crops, strict=True):
            composed = Image.blend(crop, Image.new("RGB", crop.size, choice["backing"]),
                                   choice["alpha"] / 255)
            results.append((box, choice["alpha"], displayed_contrast(composed, colour),
                            choice["backing"]))
        return results

    def choose(self):
        for value, crops in self.samples.items():
            candidates = []
            for colour in HEADING_COLORS:
                for backing in BACKING_COLORS:
                    for alpha in (*range(0, 256, 8), 255):
                        ratios = []
                        for crop in crops:
                            composed = Image.blend(crop, Image.new("RGB", crop.size, backing),
                                                   alpha / 255)
                            ratio = displayed_contrast(composed, colour)
                            if ratio < TEXT_CONTRAST_TARGET:
                                break
                            ratios.append(ratio)
                        else:
                            candidates.append({"colour": colour, "backing": backing,
                                               "alpha": alpha, "min_ratio": min(ratios)})
                            break
            if not candidates:
                raise ValueError("No readable local heading treatment")
            self.choices[value] = min(candidates, key=lambda item: item["alpha"])
        self.samples.clear()
