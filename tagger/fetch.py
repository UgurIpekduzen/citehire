"""Fetch the name tagger's files at pinned revisions and check their hashes.

Run by `task tagger-install` inside the tagger's own environment. Every file
is taken at a fixed revision of its repository and compared with a sha256
written here; a file that differs is deleted and the install stops. The
weights are pickle files, so a swapped file would be code that runs when the
model is loaded: the hash check is the first of two guards (the second is
that GLiNER loads them with `weights_only=True`, which the tests keep true).

The checkpoint loads its encoder (`microsoft/mdeberta-v3-base`) by name from
the hub, so the encoder is fetched here too and the copy of the checkpoint's
config points to the local folder. The original config is kept beside it and
checked against its own hash.

What this does not do: say the models are safe or good (the measurement is
in `eval/results/ner_trial.md`), or run offline: it needs the network once.
"""

import hashlib
import json
import sys
from pathlib import Path

from huggingface_hub import snapshot_download

TARGET = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/tagger")
MODEL = (
    "urchade/gliner_multi_pii-v1",
    "1fcf13e85f4eef5394e1fcd406cf2ca9ea82351d",
)
ENCODER = (
    "microsoft/mdeberta-v3-base",
    "a0484667b22365f84929a935b5e50a51f71f159d",
)
HASHES = {
    "pii/pytorch_model.bin": (
        "3003753fba99e40645cf088c7367a2c6211fc174897dc64f1f9c147c29d18d2d"
    ),
    "pii/gliner_config.json": (
        "2088bee85f50849dea2ab4cf411ab5cf3aaaf7c8a45c23412035978b2bc02801"
    ),
    "mdeberta/pytorch_model.bin": (
        "6f89419baf0f1aaad5cab7d53901e36a8c1af8f6b4ab58b15db9af32df656ead"
    ),
    "mdeberta/config.json": (
        "bcffcd343dc5efa5ef2d5a58d2b405eed108f01cc45b48d0a907b333ec41801f"
    ),
    "mdeberta/spm.model": (
        "13c8d666d62a7bc4ac8f040aab68e942c861f93303156cc28f5c7e885d86d6e3"
    ),
    "mdeberta/tokenizer_config.json": (
        "3f3978e0c036f2c2588cac34a6047cbb0af0b0dc1814254e291028529805496d"
    ),
}


def sha256(path: Path) -> str:
    """Return the sha256 of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    """Download both repositories, verify, and write the local config."""
    snapshot_download(
        MODEL[0],
        revision=MODEL[1],
        local_dir=TARGET / "pii",
        allow_patterns=["gliner_config.json", "pytorch_model.bin"],
    )
    snapshot_download(
        ENCODER[0],
        revision=ENCODER[1],
        local_dir=TARGET / "mdeberta",
        allow_patterns=[
            "config.json",
            "spm.model",
            "tokenizer_config.json",
            "pytorch_model.bin",
        ],
    )
    for name, wanted in HASHES.items():
        path = TARGET / name
        if sha256(path) != wanted:
            path.unlink()
            print(f"hash differs, file deleted: {name}", file=sys.stderr)
            return 1
    original = TARGET / "pii" / "gliner_config.json"
    config = json.loads(original.read_text(encoding="utf-8"))
    config["model_name"] = str((TARGET / "mdeberta").resolve())
    local = TARGET / "pii-local"
    local.mkdir(exist_ok=True)
    (local / "gliner_config.json").write_text(
        json.dumps(config), encoding="utf-8"
    )
    link = local / "pytorch_model.bin"
    if not link.exists():
        link.symlink_to((TARGET / "pii" / "pytorch_model.bin").resolve())
    print("tagger files fetched and verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
