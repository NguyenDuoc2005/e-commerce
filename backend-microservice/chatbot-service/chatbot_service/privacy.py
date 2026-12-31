"""Replace sensitive spans only. Normalized text is never stored or returned."""

import re
import unicodedata


class UnsafeText(ValueError):
    """The sensitive-span boundary could not be determined safely."""


def _normalized(text):
    chars, positions = [], []
    for index, char in enumerate(text):
        if unicodedata.category(char) in {"Cf", "Mn"}:
            continue
        for value in unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", char)).casefold():
            if unicodedata.category(value) in {"Cf", "Mn"}:
                continue
            if value == "đ":
                value = "d"
            if value.isdecimal():
                value = str(unicodedata.decimal(value))
            chars.append(" " if value.isspace() else value)
            positions.append(index)
    return "".join(chars), positions


def redact(text):
    try:
        return _redact(text)
    except UnsafeText:
        raise
    except Exception:
        raise UnsafeText("Privacy filter unavailable") from None


def _redact(text):
    if not isinstance(text, str) or len(text) > 16000:
        raise UnsafeText("Unsupported text")
    normal, mapping = _normalized(text)
    spans = []
    existing_labels = [(m.start(), m.end()) for m in re.finditer(
        r"\[(?:sdt|dia chi|email|token|ten|thong tin ca nhan)\]", normal)]

    def add(start, end, label):
        if start >= end:
            return
        first, last = mapping[start], mapping[end - 1] + 1
        while last < len(text) and unicodedata.category(text[last]) in {"Cf", "Mn"}:
            last += 1
        spans.append((first, last, label))

    patterns = [
        (r"(?<!\w)(?:\+84|0)(?:[\s().-]*\d){9,10}(?![\s().-]*\d)", "[SĐT]"),
        (r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+", "[EMAIL]"),
        (r"\bbearer\s+[a-z0-9._~+/=-]+", "[TOKEN]"),
        (r"\beyj[a-z0-9_-]+\.[a-z0-9_-]+\.[a-z0-9_-]+", "[TOKEN]"),
        (r"\b(?:sk|sk-ant|sk-proj)[-_][a-z0-9_-]{8,}", "[TOKEN]"),
    ]
    for pattern, label in patterns:
        for match in re.finditer(pattern, normal):
            add(match.start(), match.end(), label)

    # Explicit labels delimit values. Keep labels and punctuation outside replacements.
    labels = [
        (r"\b(?:sdt|so dien thoai|dien thoai|phone)(?: (?:cua )?(?:minh|toi))?\s*(?::|la)?\s*", "[SĐT]"),
        (r"\b(?:dia chi(?: (?:cua )?(?:minh|toi))?|giao den|gui den)\s*(?::|la)?\s*", "[ĐỊA CHỈ]"),
        (r"\b(?:ho ten|ten nguoi nhan)\s*(?::|la)?\s*", "[TÊN]"),
        (r"\b(?:so tai khoan|tai khoan ngan hang|so the|cccd|cmnd)\s*(?::|la)?\s*", "[THÔNG TIN CÁ NHÂN]"),
    ]
    for pattern, label in labels:
        for match in re.finditer(pattern, normal):
            if any(first <= match.start() < last for first, last in existing_labels):
                continue
            start = match.end()
            # Preserve already-redacted labels exactly (idempotent filtering).
            if start >= len(normal) or normal[start] == "[":
                continue
            rest = normal[start:]
            if re.match(r"(?:la )?(?:gi|o dau|the nao|bao nhieu|nhan la gi|giao hang o dau)\b", rest):
                continue
            boundary = re.search(r"[!?;\n]|\.(?=\s|$)", text[mapping[start]:])
            end = len(normal)
            if boundary:
                original_end = mapping[start] + boundary.start()
                end = next((i for i in range(start, len(mapping)) if mapping[i] >= original_end), len(normal))
            while end > start and normal[end - 1].isspace():
                end -= 1
            value = normal[start:end]
            assigned = bool(re.search(r"(?:\bla\s*|:)\s*$", match.group()))
            if not assigned:
                if label == "[TÊN]":
                    if re.match(r"(?:co|khong|cua|nhu|can)\b", value):
                        continue
                elif not re.match(r"(?:[+(]?\d|so\s+\d)", value):
                    # Merely mentioning a category isn't supplying its value.
                    continue
            # A label without an unambiguous value must not swallow the user's request.
            if not value or re.search(r"\b(?:tim|chon|size|co\s+\d|gia\s+\d|doi do|toi da|duoi\s+\d)\b", value):
                raise UnsafeText("Ambiguous sensitive span")
            add(start, end, label)

    # Address without an explicit 'địa chỉ' label, including a house number of 42.
    for match in re.finditer(r"\bso\s+\d+[a-z]?\s+(?:duong|ngo|hem|pho)\b", normal):
        start = match.start()
        boundary = re.search(r"[!?;\n]|\.(?=\s|$)", text[mapping[start]:])
        original_end = mapping[start] + boundary.start() if boundary else len(text)
        end = next((i for i in range(start, len(mapping)) if mapping[i] >= original_end), len(normal))
        if re.search(r"\b(?:tim|chon|size|gia\s+\d|doi do)\b", normal[start:end]):
            raise UnsafeText("Ambiguous sensitive span")
        add(start, end, "[ĐỊA CHỈ]")

    for match in re.finditer(r"(?<!\w)\d(?:[ -]?\d){11,18}(?!\d)", normal):
        # Prices with a currency unit remain business data, not an account number.
        if re.match(r"(?:[.,][0-9]{1,6})?\s*(?:d\b|vnd\b|dong\b|₫)", normal[match.end():]):
            continue
        add(match.start(), match.end(), "[THÔNG TIN CÁ NHÂN]")

    merged = []
    for start, end, label in sorted(spans):
        if merged and start < merged[-1][1]:
            old_start, old_end, old_label = merged[-1]
            merged[-1] = (old_start, max(end, old_end), label if label == old_label else "[THÔNG TIN CÁ NHÂN]")
        else:
            merged.append((start, end, label))
    result, offset = [], 0
    for start, end, label in merged:
        result.extend((text[offset:start], label))
        offset = end
    result.append(text[offset:])
    return "".join(result)
