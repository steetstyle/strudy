"""Exercise the configured local Apple Silicon pipeline with synthetic inputs."""
import base64
import io
import json
import subprocess
import tempfile
from pathlib import Path

from common import ENGINE_PYTHON
from acceleration import torch_device, video_encoder
from models import selection


def main():
    import torch
    import av
    from lesson_vision import Clip, ocr
    from PIL import Image, ImageDraw, ImageFont
    from local_summary import Ranker, local_post, writer_identity

    device = torch_device(torch)
    print("PyTorch", device, torch.ones(8, device=device).sum().item())
    encoder = video_encoder(True)
    print("PyAV", encoder)
    image = Image.new("RGB", (720, 1080), "white")
    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 64)
    ImageDraw.Draw(image).text((40, 80), "Study notes", font=font, fill="black")
    with ocr() as read:
        if "study notes" not in read(image).lower():
            raise RuntimeError("Apple Vision OCR failed")
    clip = Clip()
    print("CLIP", clip.text(["Study notes"]) @ clip.picture(image))
    with tempfile.TemporaryDirectory() as tmp:
        movie = Path(tmp) / "test.mp4"
        with av.open(str(movie), "w") as out:
            stream = out.add_stream(encoder, rate=30)
            stream.codec_context.width, stream.codec_context.height = image.size
            stream.codec_context.pix_fmt = "yuv420p"
            stream.codec_context.bit_rate = 8_000_000
            for packet in stream.encode(av.VideoFrame.from_image(image)):
                out.mux(packet)
            for packet in stream.encode():
                out.mux(packet)
        with av.open(str(movie)) as src:
            next(src.decode(video=0))
        job = Path(tmp) / "job.json"
        wav = Path(tmp) / "test.wav"
        job.write_text(json.dumps(dict(engine="kokoro", voice="af_heart",
                                       items=[dict(text="Study notes.", out=str(wav))])))
        subprocess.run([str(ENGINE_PYTHON["kokoro"]), str(Path(__file__).parent / "engines/worker.py"),
                        str(job)], check=True)
        from align import Aligner
        aligner = Aligner(local_files_only=True)
        print("Wav2Vec2", aligner.device, wav.stat().st_size, "bytes")
        transcript = aligner.greedy(aligner.logprobs(aligner.load_16k(wav)))
        print("ASR", transcript)
        if "study notes" not in transcript.lower():
            raise RuntimeError("Kokoro speech did not match the test phrase")
    ranker = Ranker()
    pairs = [("The sky is blue.", "The sky has a color.")]
    print("MiniLM", ranker.encode([pairs[0][0]]).shape, ranker.scores(pairs))
    print("NLI", ranker.entailment(pairs))
    pick = selection()
    for model in dict.fromkeys([pick["text"], pick["vision"]]):
        writer_identity(model)
        info = local_post("show", {"model": model})
        print(model, info.get("details"), info.get("capabilities"))
        if model == "qwen4:35b-a3b-dflash2-nvfp4" and info.get("details", {}).get("runner") != "mlx":
            raise RuntimeError("The selected Qwen4 package requires an MLX-enabled Ollama build")
        if model == pick["vision"] and "vision" not in info.get("capabilities", []):
            raise RuntimeError("Vision support missing")
    buf = io.BytesIO()
    Image.new("RGB", (256, 256), "red").save(buf, "PNG")
    for stage, question, expected in [("text", "What is two plus three? Give one digit.", "5"),
                                      ("vision", "What color is the image? One English word.", "red")]:
        msg = dict(role="user", content=question)
        if stage == "vision":
            msg["images"] = [base64.b64encode(buf.getvalue()).decode()]
        schema = dict(type="object", properties=dict(answer=dict(type="string")), required=["answer"])
        response = local_post("chat", dict(model=pick[stage], messages=[msg], format=schema,
                              stream=False, options=dict(temperature=0, num_ctx=4096)), timeout=600)
        answer = json.loads(response["message"]["content"])["answer"]
        if str(answer).strip().lower() != expected:
            raise RuntimeError(f"{stage} returned {answer!r}")
        print(stage, answer)
    print("Mac checks passed")


if __name__ == "__main__":
    main()
