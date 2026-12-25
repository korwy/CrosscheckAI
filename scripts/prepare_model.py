"""Download only the two pinned public MiniLM assets, verify bytes and load the encoder."""

from hashlib import file_digest
from pathlib import Path
from shutil import copyfile

from claimscope.embeddings import MODEL_DIR, REVISION, encoder

HASHES = {
    "model.safetensors": "53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
}


def check(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest() == HASHES[path.name]


def main():
    for name in HASHES:
        path = MODEL_DIR / name
        if not path.is_file():
            from huggingface_hub import hf_hub_download

            source = Path(
                hf_hub_download(
                    "sentence-transformers/all-MiniLM-L6-v2", filename=name, revision=REVISION
                )
            )
            if not check(source):
                raise ValueError(f"Unexpected contents for {name}. Check the pinned model cache.")
            if not path.exists():
                path.parent.mkdir(exist_ok=True, parents=True)
                copyfile(source, path)
        if not check(path):
            raise ValueError(f"Unexpected contents for {name}. Inspect the local cache.")
        print(f"{name} verified")
    if encoder() is None:
        raise RuntimeError("Enable CLAIMSCOPE_EMBEDDINGS and install the locked dependencies.")
    print(f"MiniLM {REVISION} ready")


if __name__ == "__main__":
    main()
