"""The only code that uses the network. Revisions are pinned and every file is checked with SHA-256."""
import hashlib
import os
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

from huggingface_hub import hf_hub_download
from tqdm.auto import tqdm

from models import ALL_MODELS, RUNTIMES, model_path


# host.py parses this line.
def report(done, total):
    try:
        print(f"@progress {done} {total}", flush=True)
    except OSError:  # the helper is gone: do not keep downloading alone
        os._exit(1)


class Progress(tqdm):
    def __init__(self, *a, **k):
        k["file"], k["disable"] = open(os.devnull, "w"), False
        super().__init__(*a, **k)
        self.sent = 0.0

    def update(self, n=1):
        r = super().update(n)
        if self.total and time.monotonic() - self.sent >= 0.3:
            self.sent = time.monotonic()
            report(self.n, self.total)
        return r


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(model_id):
    spec = ALL_MODELS[model_id]
    dest = model_path(model_id)
    for i, (name, expected) in enumerate(spec["files"].items(), 1):
        print(f"{spec['title']}: file {i}/{len(spec['files'])} {name}", flush=True)
        target = dest / name
        if target.exists() and sha256(target) == expected:
            continue
        hf_hub_download(spec["repo"], name, revision=spec["revision"], local_dir=dest, tqdm_class=Progress,
                        token=False)  # never send a saved Hugging Face login
        if sha256(target) != expected:
            target.unlink()
            raise SystemExit(f"hash mismatch: {model_id}/{name} (deleted)")
    print(f"ok: {model_id}")


def fetch_runtime(name):
    spec = RUNTIMES[name]
    dest = spec["dir"]
    if (dest / spec["check"]).exists():
        print(f"ok: {name}")
        return
    print(f"{name}: translation runtime", flush=True)
    dest.mkdir(parents=True, exist_ok=True)
    zpath = dest.with_suffix(".zip")
    if not zpath.exists() or sha256(zpath) != spec["sha256"]:
        urllib.request.urlretrieve(spec["url"], zpath, lambda i, bs, total: total > 0 and i % 64 == 0 and report(i * bs, total))
    if sha256(zpath) != spec["sha256"]:
        zpath.unlink()
        raise SystemExit(f"hash mismatch: {name} (deleted)")
    with zipfile.ZipFile(zpath) as z:
        for m in z.namelist():  # block path traversal
            if Path(m).is_absolute() or ".." in Path(m).parts:
                raise SystemExit(f"bad path in zip: {m}")
        z.extractall(dest)
    zpath.unlink()
    print(f"ok: {name}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(f"usage: download_models.py MODEL_ID ...  ({', '.join(ALL_MODELS)})")
    for mid in sys.argv[1:]:
        if mid not in ALL_MODELS and mid not in RUNTIMES:
            raise SystemExit(f"unknown model: {mid}")
        for dep in ALL_MODELS.get(mid, {}).get("needs", []):
            fetch_runtime(dep) if dep in RUNTIMES else fetch(dep)
        fetch_runtime(mid) if mid in RUNTIMES else fetch(mid)
