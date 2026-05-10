from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Iterator, Optional

from corpus import Corpus, Email
from utils import read_classification_from_file


@dataclass
class LabeledEmail(Email):
    label: Optional[str] = None


class TrainingCorpus(Corpus):
    def __init__(self, corpus_dir: str) -> None:
        super().__init__(corpus_dir)
        self._labels = self._load_labels()

    def _find_label_file(self) -> Optional[str]:
        # Hledá soubor s klasifikací v kořeni korpusu
        candidates = []
        for name in os.listdir(self.corpus_dir):
            if not name.startswith("!"):
                continue
            low = name.lower()
            if any(k in low for k in ("truth", "label", "class", "classification")):
                p = os.path.join(self.corpus_dir, name)
                if os.path.isfile(p):
                    candidates.append(p)
        candidates.sort()
        return candidates[0] if candidates else None

    def _load_labels(self) -> dict:
        path = self._find_label_file()
        if not path:
            return {}
        try:
            return read_classification_from_file(path)
        except Exception:
            return {}

    def emails(self) -> Iterator[LabeledEmail]:
        for e in super().emails():
            lab = self._labels.get(e.id)
            yield LabeledEmail(id=e.id, subject=e.subject, sender=e.sender, body=e.body, label=lab)
