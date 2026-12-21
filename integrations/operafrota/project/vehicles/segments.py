"""Public segment names and compatibility with existing imports and saved filters."""

SEGMENT_LABELS = {"GF": "GF", "MEOO": "ASSINATURA", "RAC": "RAC"}


def normalize_segment(value):
    code = str(value or "").strip().upper()
    return "MEOO" if code in {"MEOO", "MEO", "ASSINATURA"} else code


def segment_label(value):
    return SEGMENT_LABELS.get(normalize_segment(value), str(value or ""))
