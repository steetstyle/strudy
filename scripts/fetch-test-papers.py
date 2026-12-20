"""Download the two versioned arXiv PDFs used by the reader integration tests."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

PAPERS = {
    "p03_vaswani2017": ("1706.03762v7", "bdfaa68d8984f0dc02beaca527b76f207d99b666d31d1da728ee0728182df697"),
    "p04_bayram2025": ("2508.14292v3", "80540791dd4c33fe18b59a1c2f937c6aaf8d2e16e1e77f5022612a92190d0413"),
}


def fetch(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, (version, digest) in PAPERS.items():
        path = folder / f"{name}.pdf"
        if path.exists():
            if sha256(path.read_bytes()).hexdigest() != digest:
                raise SystemExit(f"{path} differs from arXiv {version}. Existing file left unchanged.")
        else:
            with urlopen(f"https://arxiv.org/pdf/{version}", timeout=90) as response:
                data = response.read()
            if sha256(data).hexdigest() != digest:
                raise SystemExit(f"Checksum mismatch for arXiv {version}")
            with path.open("xb") as out:
                out.write(data)
        print(f"Verified {version}  {path}")


if __name__ == "__main__":
    fetch(Path(__file__).resolve().parents[1] / "sources")
