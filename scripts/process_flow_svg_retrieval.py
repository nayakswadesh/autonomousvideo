"""Isolated local candidate retrieval. No imports into the production pipeline."""
from __future__ import annotations

import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "src/autonomous_studio/assets/semantic/phosphor/regular"
STOP = set("a an the of to in on for from with and or as is are be can may its their those that this into some through each".split())
# A small, explicit general vocabulary; these are candidate suggestions, never approvals.
# Frozen before the six-example model test. It does not contain project/stage IDs.
ALIASES = {
    "water": ["drop", "waves"], "liquid": ["drop"],
    "pressure": ["gauge"], "temperature": ["thermometer"],
    "heat": ["thermometer", "fire"], "cold": ["snowflake"],
    "light": ["sparkle", "lightbulb", "sun"],
    "chemical": ["flask", "test-tube"], "alkaloid": ["flask", "test-tube"],
    "radiation": ["radioactive", "atom"], "particle": ["circle", "atom"],
    "electric": ["lightning"], "charge": ["lightning"],
    "food": ["fork-knife", "bowl-food"], "eat": ["fork-knife", "bowl-food"],
    "store": ["archive-box", "package"], "reserve": ["archive-box", "battery-full"],
    "insect": ["bug"], "ant": ["bug"], "mite": ["bug"],
    "prey": ["bug", "fish"], "seed": ["grains", "plant"],
    "bird": ["bird"], "snake": ["snake"], "fish": ["fish"],
    "leaf": ["leaf", "plant"], "plant": ["plant", "leaf"],
    "move": ["arrows-left-right"], "fold": ["arrows-in"],
    "accumulate": ["stack", "stack-plus"], "attack": ["sword", "shield-warning"],
    "sound": ["speaker-high", "waveform"], "measure": ["ruler", "gauge"],
}
IRREGULAR = {"leaves": "leaf", "eaten": "eat", "eating": "eat", "stored": "store",
             "folding": "fold", "charged": "charge", "droppings": "droppings",
             "supplied": "supply", "attacked": "attack", "moving": "move"}


def tokens(text):
    result = []
    for word in re.findall(r"[a-z0-9]+", text.casefold()):
        word = IRREGULAR.get(word, word)
        if word.endswith("s") and len(word) > 3 and not word.endswith("ss"):
            word = word[:-1]
        if word not in STOP and word not in result:
            result.append(word)
    return result


class IconIndex:
    def __init__(self, folder=LIBRARY):
        self.names = sorted(p.stem for p in folder.glob("*.svg"))
        self.words = {name: set(tokens(name)) for name in self.names}
        self.df = {}
        for terms in self.words.values():
            for term in terms:
                self.df[term] = self.df.get(term, 0)+1

    def retrieve(self, concept, limit=8):
        terms = tokens(concept)
        aliases = {}
        for term in terms:
            for name in ALIASES.get(term, []):
                if name in self.words:
                    aliases.setdefault(name, []).append(term)
        hits = []
        for name in self.names:
            overlap = sorted(set(terms) & self.words[name])
            score = sum(1+math.log((len(self.names)+1)/(self.df[t]+1)) for t in overlap)
            if name in aliases:
                score += 7
            if not score:
                continue
            if len(self.words[name]) == 1:
                score += 1
            hits.append(dict(asset_id="phosphor/"+name, name=name, score=round(score, 3),
                             exact_tokens=overlap, alias_terms=aliases.get(name, [])))
        hits.sort(key=lambda row: (-row["score"], row["name"]))
        return hits[:limit]
