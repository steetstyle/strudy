"""A small, synthetic text PDF for offline end-to-end tests, with no third-party fixture."""
import textwrap


def write_pdf(path):
    lines=[
        "A Small Study of Reading Breaks",
        "Abstract",
        "We investigate whether a short break between paragraphs can help readers remember a story. "
        "In a simulated experiment, two groups read the same short passages at a fixed speed. "
        "The group that took breaks recalled more details after one week.",
        "1 Introduction",
        "Reading on a small screen can make it difficult to keep track of earlier details. "
        "Our study explores the role of short breaks during a single reading session. "
        "The aim of the study is to examine delayed recall of factual information.",
        "2 Method",
        "We recruited forty volunteers and assigned them to two groups of equal size. "
        "Each participant read a short story containing twenty facts about a fictional town. "
        "We asked the first group to pause after each paragraph. The second group read without any breaks.",
        "3 Results",
        "We found that readers who took breaks remembered twelve facts on average. "
        "In contrast, readers who continued without a break recalled nine facts on average. "
        "The difference was smaller when both groups took the test immediately after reading.",
        "4 Limitations",
        "The small sample limits our ability to generalize these findings to other readers. "
        "We did not test longer stories or passages in other languages. "
        "The task may not reflect how students read a textbook at home.",
    ]
    content=["BT 60 775 Td"]
    for line in lines:
        title=len(line)<45
        content.append("/F1 "+("15" if title else "11")+" Tf")
        for part in textwrap.wrap(line,88):
            content.append(f"({part}) Tj 0 -16 Td")
        content.append("0 -8 Td")
    stream=("\n".join([*content,"ET"])+"\n").encode()
    parts=[b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
           b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 810] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
           b"<< /Length %d >>\nstream\n"%len(stream)+stream+b"endstream",
           b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    pdf=bytearray(b"%PDF-1.4\n")
    xref=["0000000000 65535 f "]
    for j,part in enumerate(parts,1):
        xref.append(f"{len(pdf):010} 00000 n ")
        pdf.extend(f"{j} 0 obj\n".encode()+part+b"\nendobj\n")
    pos=len(pdf)
    pdf.extend(("xref\n0 6\n"+"\n".join(xref)+f"\ntrailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{pos}\n%%EOF\n").encode())
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_bytes(pdf)


if __name__=="__main__":
    import hashlib
    import json
    import os
    from pathlib import Path
    import subprocess
    import sys
    import tempfile

    def snapshots(folder):
        return {f.name:(f.stat().st_mtime_ns,hashlib.sha256(f.read_bytes()).hexdigest())
                for f in folder.iterdir() if f.is_file()}

    with tempfile.TemporaryDirectory(prefix="strudy-queue-") as temp:
        project=Path(temp)
        dest=project/"output"/"updated"
        source=project/"sources"/"Local Reading Trial.pdf"
        env=dict(os.environ,STRUDY_PROJECT=temp,STRUDY_OUTPUT=str(dest),HF_HUB_OFFLINE="1",PYTHONUTF8="1")
        command=[sys.executable,"-u",str(Path(__file__).resolve().parents[1]/"produce.py"),"--inbox"]
        write_pdf(source)
        subprocess.run(command,env=env,check=True)
        receipt=next(dest.glob("paper_*/checks.json"))
        checks=json.loads(receipt.read_text(encoding="utf-8"))
        assert checks["passed"] and checks["coverage"]["body"]["expanded"]==5
        assert checks["refinement"]["checked"]>0 and checks["refinement"]["digest"]
        assert checks["tracks"]["listen"]["short_summary_sentences"]==checks["tracks"]["deep"]["short_summary_sentences"]>0
        adaptive=checks["tracks"]["topics"]
        assert adaptive["words"]>0 and adaptive["goals"]>0 and adaptive["missing"]==0
        text=json.loads((receipt.parent/"topic-text.json").read_text(encoding="utf-8"))
        assert text["words"]==adaptive["words"] and text["goals"]==adaptive["goals"]
        final=json.loads((receipt.parent/"audio-review.json").read_text(encoding="utf-8"))
        assert final["fingerprint"]==text["fingerprint"] and final["counts"]["clips"]==adaptive["sentences"]
        original=snapshots(receipt.parent)
        assert any(f.endswith(".mp4") for f in original) and sum(f.endswith(".m4a") for f in original)==5
        source.write_bytes(b"%PDF-1.4 simulated broken file")
        bad=subprocess.run(command,env=env,capture_output=True)
        assert bad.returncode and snapshots(receipt.parent)==original
        write_pdf(source)
        subprocess.run(command,env=env,check=True)
        assert snapshots(receipt.parent)==original
        print("PDF, yerel üretim, bozuk girdi ve aynı dosyayı yeniden ekleme kontrolleri geçti.")
