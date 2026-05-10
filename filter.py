from __future__ import annotations

import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from html import unescape
from typing import Any, Dict, Iterator, List, Optional, Tuple

OK = "OK"
SPAM = "SPAM"

_WORD = re.compile(r"[A-Za-zÀ-ž0-9]+(?:'[A-Za-zÀ-ž0-9]+)?")
_URL = re.compile(r"(https?://|www\.)", re.IGNORECASE)
_EMAIL = re.compile(r"\b[\w.\-+]+@[\w.\-]+\.\w+\b")
_MONEY = re.compile(r"[$€£]\s?\d+|\b\d+\s?(usd|eur|gbp)\b", re.IGNORECASE)
_TAGS = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")

# Slabé "spam" slovníky (rychlé, bez NLP knihoven)
_SPAM_WORDS = {
    "free", "winner", "win", "prize", "bonus", "promo", "offer", "limited",
    "discount", "casino", "loan", "credit", "viagra", "bitcoin", "invest",
    "urgent", "congratulations", "unsubscribe", "click", "buy", "deal",
}
_CZ_HINTS = {"sleva", "vyhra", "výhra", "nabídka", "bonus", "akce", "půjčka", "levně", "klikněte"}


def _s(x: Any) -> str:
    if x is None:
        return ""
    if isinstance(x, str):
        return x
    try:
        return str(x)
    except Exception:
        return ""


def _norm_label(x: Any) -> Optional[str]:
    if x is None:
        return None
    t = _s(x).strip().upper()
    if t in {SPAM, "S", "1"}:
        return SPAM
    if t in {OK, "HAM", "H", "0"}:
        return OK
    return t or None


def _tokenize(text: str) -> List[str]:
    return _WORD.findall((text or "").lower())


def _bigrams(tokens: List[str], max_tokens: int = 260) -> List[str]:
    n = min(len(tokens), max_tokens)
    return [tokens[i] + "_" + tokens[i + 1] for i in range(n - 1)]


def _char_ngrams(text: str, n: int = 4, max_grams: int = 700) -> List[str]:
    # Lehký char model (pomáhá na datasetu s jiným stylem spamu)
    t = _WS.sub(" ", (text or "").lower())
    t = t[:2500]  # limit kvůli času
    if len(t) < n:
        return []
    out = []
    step = 2  # zrychlení (nebrat každý posun)
    for i in range(0, len(t) - n + 1, step):
        out.append(f"__c{n}__" + t[i:i+n])
        if len(out) >= max_grams:
            break
    return out


def _strip_html(html: str) -> str:
    # Jednoduché odstranění tagů
    if not html:
        return ""
    s = unescape(html)
    s = _TAGS.sub(" ", s)
    s = s.replace("&nbsp;", " ")
    return _WS.sub(" ", s).strip()


def _meta(subject: str, sender: str, body: str) -> List[str]:
    # Pár silných a rychlých signálů
    subject = subject or ""
    sender_l = (sender or "").lower()
    body = body or ""

    feats: List[str] = []

    # URL/count
    url_cnt = len(re.findall(r"(https?://|www\.)", subject + " " + body, flags=re.IGNORECASE))
    if url_cnt >= 1:
        feats.append("__URL__")
    if url_cnt >= 2:
        feats.append("__URL2__")
    if url_cnt >= 5:
        feats.append("__URL5__")

    if _MONEY.search(subject) or _MONEY.search(body):
        feats.append("__MONEY__")
    if _EMAIL.search(body):
        feats.append("__EMAIL__")

    excls = subject.count("!") + body.count("!")
    if excls >= 3:
        feats.append("__EXCL__")
    if excls >= 8:
        feats.append("__EXCL8__")

    # CAPS / digits ratio
    txt = (subject + " " + body)[:3000]
    if txt:
        upp = sum(1 for ch in txt if ch.isupper())
        dig = sum(1 for ch in txt if ch.isdigit())
        al = sum(1 for ch in txt if ch.isalpha())
        if al > 0 and upp / al > 0.35:
            feats.append("__CAPS__")
        if len(txt) > 0 and dig / len(txt) > 0.18:
            feats.append("__DIGITS__")

    # Sender hints
    if "noreply" in sender_l or "no-reply" in sender_l:
        feats.append("__NOREPLY__")
    if "@" in sender_l and any(tld in sender_l for tld in (".ru", ".cn", ".tk", ".top", ".xyz")):
        feats.append("__TLD__")

    # Keyword hits
    toks = set(_tokenize(subject + " " + body))
    if toks & _SPAM_WORDS:
        feats.append("__KW__")
    if toks & _CZ_HINTS:
        feats.append("__KW_CZ__")

    return feats


def extract_features(subject: str, sender: str, body: str) -> List[str]:
    base = (subject or "") + "\n" + (body or "")
    toks = _tokenize(base)

    feats: List[str] = []
    feats.extend(toks)
    feats.extend(_bigrams(toks))
    feats.extend(_meta(subject, sender, body))
    feats.extend(_char_ngrams(base, n=4))
    return feats


def _read_email_file(path: str) -> Tuple[str, str, str]:
    # Čtení emailu; když není text/plain, vezmeme i HTML
    try:
        with open(path, "rb") as f:
            msg = BytesParser(policy=policy.default).parse(f)

        subject = str(msg.get("subject", "") or "")
        sender = str(msg.get("from", "") or "")

        plain_parts: List[str] = []
        html_parts: List[str] = []

        if msg.is_multipart():
            for part in msg.walk():
                ctype = (part.get_content_type() or "").lower()
                if ctype == "text/plain":
                    try:
                        plain_parts.append(part.get_content())
                    except Exception:
                        pass
                elif ctype == "text/html":
                    try:
                        html_parts.append(part.get_content())
                    except Exception:
                        pass
        else:
            ctype = (msg.get_content_type() or "").lower()
            try:
                content = msg.get_content()
            except Exception:
                content = ""
            if ctype == "text/html":
                html_parts.append(content)
            else:
                plain_parts.append(content)

        body = "\n".join(plain_parts).strip()
        if not body and html_parts:
            body = _strip_html("\n".join(html_parts))
        return subject, sender, body
    except Exception:
        return "", "", ""


def _load_labels_from_dir(dirpath: str) -> Dict[str, str]:
    # Načtení !truth / !labels / ...
    cand: List[str] = []
    for name in os.listdir(dirpath):
        if not name.startswith("!"):
            continue
        low = name.lower()
        if any(k in low for k in ("truth", "label", "class", "classification")):
            p = os.path.join(dirpath, name)
            if os.path.isfile(p):
                cand.append(p)
    cand.sort()
    if not cand:
        return {}
    labels: Dict[str, str] = {}
    try:
        with open(cand[0], "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                parts = line.split()
                if len(parts) != 2:
                    continue
                mid, lab = parts
                labels[mid] = lab
    except Exception:
        return {}
    return labels


@dataclass
class _Mail:
    mid: str
    subject: str
    sender: str
    body: str
    label: Optional[str] = None


def _extract_from_obj(mid: str, obj: Any, need_label: bool) -> _Mail:
    if isinstance(obj, dict):
        subject = _s(obj.get("subject"))
        sender = _s(obj.get("from") or obj.get("sender"))
        body = _s(obj.get("body") or obj.get("text") or obj.get("content"))
        raw_label = (obj.get("label") or obj.get("classification")) if need_label else None
        return _Mail(mid=mid, subject=subject, sender=sender, body=body, label=_norm_label(raw_label))

    subject = _s(getattr(obj, "subject", ""))
    sender = _s(getattr(obj, "sender", "") or getattr(obj, "from_", "") or getattr(obj, "from", ""))
    body = _s(getattr(obj, "body", "") or getattr(obj, "text", "") or getattr(obj, "content", ""))

    if not body and hasattr(obj, "get_body") and callable(getattr(obj, "get_body")):
        body = _s(obj.get_body())

    raw_label = None
    if need_label:
        if hasattr(obj, "label"):
            raw_label = getattr(obj, "label")
        elif hasattr(obj, "classification"):
            raw_label = getattr(obj, "classification")
        elif hasattr(obj, "get_label") and callable(getattr(obj, "get_label")):
            raw_label = obj.get_label()

    return _Mail(mid=mid, subject=subject, sender=sender, body=body, label=_norm_label(raw_label))


def _try_get_item(corpus: Any, mid: str) -> Any:
    for name in ("get_email", "get_mail", "get_message", "email", "mail"):
        if hasattr(corpus, name) and callable(getattr(corpus, name)):
            try:
                return getattr(corpus, name)(mid)
            except Exception:
                pass
    try:
        return corpus[mid]
    except Exception:
        return None


def _iter_dir(dirpath: str, need_label: bool) -> Iterator[_Mail]:
    labels = _load_labels_from_dir(dirpath) if need_label else {}
    files: List[str] = []
    for name in os.listdir(dirpath):
        if name.startswith("!"):
            continue
        p = os.path.join(dirpath, name)
        if os.path.isfile(p):
            files.append(p)
    files.sort()
    for p in files:
        mid = os.path.basename(p)
        subject, sender, body = _read_email_file(p)
        lab = _norm_label(labels.get(mid)) if need_label else None
        yield _Mail(mid=mid, subject=subject, sender=sender, body=body, label=lab)


def _iter_mails(corpus: Any, need_label: bool) -> Iterator[_Mail]:
    # Unit test může předat cestu (Path nebo str)
    if isinstance(corpus, (str, os.PathLike)):
        cpath = os.fspath(corpus)
        if os.path.isdir(cpath):
            yield from _iter_dir(cpath, need_label)
            return

    # Pokud existuje file_dict, klíče MUSÍ sedět
    if hasattr(corpus, "file_dict") and isinstance(getattr(corpus, "file_dict"), dict):
        fd = getattr(corpus, "file_dict")
        for mid in fd.keys():
            obj = _try_get_item(corpus, mid)
            if obj is not None:
                yield _extract_from_obj(mid, obj, need_label)
                continue
            val = fd.get(mid)
            if isinstance(val, str) and os.path.isfile(val):
                subject, sender, body = _read_email_file(val)
                yield _Mail(mid=mid, subject=subject, sender=sender, body=body, label=None)
            else:
                yield _Mail(mid=mid, subject="", sender="", body=_s(val), label=None)
        return

    if hasattr(corpus, "emails") and callable(getattr(corpus, "emails")):
        items = corpus.emails()
    elif hasattr(corpus, "__iter__"):
        items = corpus
    else:
        raise TypeError("Corpus není iterovatelný a nemá .emails()")

    for idx, item in enumerate(items):
        if isinstance(item, tuple) and len(item) == 2:
            mid = _s(item[0])
            yield _extract_from_obj(mid, item[1], need_label)
            continue

        mid = _s(getattr(item, "id", None) or getattr(item, "mid", None) or getattr(item, "name", None))
        if not mid:
            mid = str(idx)
        yield _extract_from_obj(mid, item, need_label)


def _guess_output_dir(corpus: Any) -> str:
    if isinstance(corpus, (str, os.PathLike)):
        cpath = os.fspath(corpus)
        if os.path.isdir(cpath):
            return cpath

    for attr in ("corpus_dir", "path", "root", "dir"):
        if hasattr(corpus, attr):
            v = getattr(corpus, attr)
            if isinstance(v, str) and v:
                return v

    if hasattr(corpus, "file_dict") and isinstance(getattr(corpus, "file_dict"), dict):
        fd = getattr(corpus, "file_dict")
        for v in fd.values():
            if isinstance(v, str) and os.path.isfile(v):
                return os.path.dirname(v)

    return os.getcwd()


def _write_prediction_file(out_dir: str, pred: Dict[str, str]) -> None:
    fpath = os.path.join(out_dir, "!prediction.txt")
    with open(fpath, "w", encoding="utf-8") as f:
        for mid in sorted(pred.keys()):
            f.write(f"{mid} {pred[mid]}\n")


class MyFilter:
    def __init__(self, alpha: float = 0.8, spam_bias: float = 0.25) -> None:
        # Malý bias pomáhá snížit FN (hlavně dataset 2)
        self.alpha = float(alpha)
        self.spam_bias = float(spam_bias)

        self._counts: Dict[str, Counter] = {OK: Counter(), SPAM: Counter()}
        self._totals: Dict[str, int] = {OK: 0, SPAM: 0}
        self._docs: Dict[str, int] = {OK: 0, SPAM: 0}
        self._vocab = set()

        self._log_prior: Dict[str, float] = {}
        self._log_denom: Dict[str, float] = {}
        self._trained = False

    def train(self, training_corpus: Any) -> None:
        # Učení z označených emailů
        for lab in (OK, SPAM):
            self._counts[lab].clear()
            self._totals[lab] = 0
            self._docs[lab] = 0
        self._vocab.clear()
        self._log_prior.clear()
        self._log_denom.clear()
        self._trained = False

        for m in _iter_mails(training_corpus, need_label=True):
            if m.label not in (OK, SPAM):
                continue
            feats = extract_features(m.subject, m.sender, m.body)
            self._counts[m.label].update(feats)
            self._totals[m.label] += len(feats)
            self._docs[m.label] += 1
            self._vocab.update(feats)

        total_docs = self._docs[OK] + self._docs[SPAM]
        if total_docs == 0:
            self._trained = False
            return

        self._log_prior[OK] = math.log(self._docs[OK] / total_docs) if self._docs[OK] else math.log(1e-12)
        self._log_prior[SPAM] = math.log(self._docs[SPAM] / total_docs) if self._docs[SPAM] else math.log(1e-12)

        v = max(1, len(self._vocab))
        for lab in (OK, SPAM):
            self._log_denom[lab] = math.log(self._totals[lab] + self.alpha * v)

        self._trained = True

    def _score(self, feats: List[str], lab: str) -> float:
        score = self._log_prior.get(lab, math.log(0.5))
        denom = self._log_denom.get(lab)
        if denom is None:
            return score
        freq = Counter(feats)
        c = self._counts[lab]
        for f, k in freq.items():
            num = c.get(f, 0) + self.alpha
            score += k * (math.log(num) - denom)
        return score

    def predict_one(self, subject: str, sender: str, body: str) -> str:
        if not self._trained:
            return OK
        feats = extract_features(subject, sender, body)
        s_spam = self._score(feats, SPAM) + self.spam_bias
        s_ok = self._score(feats, OK)
        return SPAM if s_spam > s_ok else OK

    def test(self, corpus: Any) -> Dict[str, str]:
        # Predikce + vytvoření !prediction.txt
        pred: Dict[str, str] = {}
        for m in _iter_mails(corpus, need_label=False):
            pred[m.mid] = self.predict_one(m.subject, m.sender, m.body)

        out_dir = _guess_output_dir(corpus)
        _write_prediction_file(out_dir, pred)
        return pred
