"""Fetch weights during setup only. No PDF is read or uploaded."""
import argparse
import subprocess

from huggingface_hub import snapshot_download
from local_summary import BI, CROSS, NLI, WRITER

FILES = ["config.json", "model.safetensors", "special_tokens_map.json",
         "added_tokens.json", "tokenizer*.json", "vocab.txt", "spm.model"]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--encoders-only", action="store_true", help="skip Ollama and DeBERTa")
    ap.add_argument("--check", action="store_true", help="check the local cache without downloads")
    args = ap.parse_args()
    for name in (BI, CROSS) if args.encoders_only else (BI, CROSS, NLI):
        print(name, flush=True)
        snapshot_download(name, allow_patterns=FILES, local_files_only=args.check)
    if not args.encoders_only:
        if not args.check:
            subprocess.run(["ollama", "pull", WRITER], check=True)
        from local_summary import writer_identity
        print(WRITER, writer_identity(WRITER))
    from local_summary import Ranker
    ranker = Ranker()
    example = "We compared the results across the two data sets."
    ranker.encode([example])
    ranker.scores([("Results", example)])
    if not args.encoders_only:
        ranker.entailment([(example, example)])
    print("Yerel özet modelleri hazır.")


if __name__ == "__main__":
    main()
