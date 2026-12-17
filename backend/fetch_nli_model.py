"""Download the pinned NLI model once into the local cache (needs network once).

    .venv/bin/python -m backend.fetch_nli_model

Files go to $PAGERMIND_NLI_DIR/<revision>/ (default .cache/nli/<revision>/).
At runtime the app reads only that folder and never downloads.
"""

import sys
import urllib.request

from .app.nli_model import FILES, REPO, REVISION, model_dir


def main() -> int:
    target = model_dir()
    for name in FILES:
        dest = target / name
        if dest.exists() and dest.stat().st_size > 0:
            print(f"have {dest}")
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{REPO}/resolve/{REVISION}/{name}"
        print(f"fetch {url}")
        tmp = dest.with_suffix(dest.suffix + ".part")
        with urllib.request.urlopen(url, timeout=120) as resp, open(tmp, "wb") as out:
            while chunk := resp.read(1 << 20):
                out.write(chunk)
        tmp.rename(dest)
    print(f"NLI model ready in {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
