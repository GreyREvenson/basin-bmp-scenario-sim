"""Strict JSON exchange and exclusive output creation."""
import json


def write_json(path, payload):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, allow_nan=False)
        stream.write("\n")


def decode_json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key {key!r}")
            result[key] = value
        return result

    def invalid(token):
        raise ValueError(f"Nonfinite JSON constant {token}")

    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
