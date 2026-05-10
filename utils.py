import os


def read_classification_from_file(path: str) -> dict:
    # Načte klasifikaci ze souboru: "<id> <SPAM|OK>"
    result = {}
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) != 2:
                raise ValueError("Neplatný formát řádku v souboru klasifikace.")
            mid, label = parts
            result[mid] = label
    return result


def safe_div(a: float, b: float) -> float:
    # Bezpečné dělení
    return 0.0 if b == 0 else a / b


def join_in_corpus(corpus_dir: str, filename: str) -> str:
    # Sestaví cestu k souboru v korpusu
    return os.path.join(corpus_dir, filename)
