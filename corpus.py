from __future__ import annotations

import os
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from typing import Iterator, List, Optional


@dataclass
class Email:
    id: str
    subject: str
    sender: str
    body: str


def _read_email_file(path: str) -> Email:
    mid = os.path.basename(path)
    with open(path, "rb") as f:
        msg = BytesParser(policy=policy.default).parse(f)

    subject = str(msg.get("subject", "") or "")
    sender = str(msg.get("from", "") or "")
    body_parts: List[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            ctype = (part.get_content_type() or "").lower()
            if ctype == "text/plain":
                try:
                    body_parts.append(part.get_content())
                except Exception:
                    pass
    else:
        try:
            body_parts.append(msg.get_content())
        except Exception:
            body_parts.append("")

    body = "\n".join(body_parts)
    return Email(id=mid, subject=subject, sender=sender, body=body)


class Corpus:
    def __init__(self, corpus_dir: str) -> None:
        self.corpus_dir = corpus_dir

    def _list_email_files(self) -> List[str]:
        files: List[str] = []
        for name in os.listdir(self.corpus_dir):
            if name.startswith("!"):
                continue
            p = os.path.join(self.corpus_dir, name)
            if os.path.isfile(p):
                files.append(p)
        files.sort()
        return files

    def emails(self) -> Iterator[Email]:
        for path in self._list_email_files():
            yield _read_email_file(path)
