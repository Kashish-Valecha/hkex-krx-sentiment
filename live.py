"""Run only with the operator's own credentials and configured public sources."""

import os


def load_keys(path):
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() in ("APIFY_TOKEN", "EXA_API_KEY") and value.strip():
                os.environ.setdefault(name.strip(), value.strip())
    return all(os.getenv(k) for k in ("APIFY_TOKEN", "EXA_API_KEY"))
