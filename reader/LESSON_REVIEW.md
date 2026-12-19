# Local English video review

Open the [collection review](http://127.0.0.1:8766/output/updated/lessons/review.html) or open a paper in Visual studio, choose **Watch the full lesson** and select **Review**. **Flagged** lists unresolved scenes. Tap a row to jump to its narration. **Inspect revised frame** jumps to the exact frame selected by the critic. **Original** and **Revised** share the same audio timeline. **Pause after sentence** stops for inspection. English captions are available in the player and as a WebVTT file.

## Reproduction

Use the existing Strudy Python environment on Windows with FFmpeg, PyAV, Windows OCR, ONNX Runtime, tokenizers, Pillow, the cached Wav2Vec2 and MiniLM weights, and the local Kokoro environment. One-time setup downloads model files. Inference uses local weights and loopback Ollama. The video process does not upload papers or recordings.

```powershell
$py = Join-Path $env:USERPROFILE '.strudy/main/Scripts/python.exe'
uv pip install --python $py lingua-language-detector==2.2.0
ollama pull qwen3:1.7b
ollama pull qwen3-vl:2b-instruct
& $py reader/setup_lesson_review.py
& $py reader/lesson_video.py
& $py reader/lesson_report.py
```

Pass a paper ID after `lesson_video.py` to build a single lesson. A completed lesson is cached by source fingerprint and renderer version. A new production job from the player runs the same review pipeline. It performs up to two repair rounds, then checks units and negative statements in a separate publication cut. Run `lesson_report.py` to refresh the collection snapshot under `output/updated/lessons` after a build. Individual lesson reviews are available as soon as the job finishes.

## What each stage establishes

1. The time-aligned extended summary provides the source sentences. Lingua checks English against Turkish, German, French and Spanish. A separate filter catches known mixed-language fragments. For these fragments the local model can select an English passage printed on the same PDF page or rephrase the linguistic finding. Numeric checks restrict changes. Kokoro and the aligner rebuild affected speech in a separate track. The original PDF and listening edition are preserved.
2. Local Qwen selects a visual form, symbols and excerpts. The renderer draws from a constrained palette. Labels are aligned to source spans before drawing. Timing, captions and page references follow the audio. This is a programmatic diagram renderer with local model decisions.
3. Wav2Vec2 transcribes audio decoded from each MP4. CLIP and Windows OCR inspect all distinct encoded frames. Qwen3-VL reviews one sustained key frame per scene against the transcript, in groups of up to four. MiniLM checks layout and symbol choices. A blank frame, missing scene, invalid timing or audio warning blocks promotion of an edited candidate.
4. The first edit responds to scene flags. For remaining flags, MiniLM ranks complementary source phrases, then selects symbols for the revised wording. The second edit is retained only when it reduces the number of flagged scenes without increasing the count of severe visual verdicts or triggering a hard media failure.
5. `review-report.json` stores per-video evidence and unresolved timecodes. `vsShifted` and `vsNext` count how often the last diagram in each scene scores higher against its own decoded speech than against speech half a lesson away or one scene ahead. This CLIP check excludes the title and scrolling transcript but keeps labels inside the diagram. `lexicalWin` includes the scrolling transcript. Neither score is a test of learner comprehension.

## Design references

The local workflow borrows the separation of audio and visual checks from [AVC-Reward](https://arxiv.org/abs/2610.22321), the rendered-frame feedback loop from [ManimCode](https://arxiv.org/abs/2611.08294) and evidence preservation from [AudienceDeck](https://arxiv.org/abs/2612.18405). These papers informed the method. The local models were not trained on their pipelines. [EffectivePresentationScorer](https://arxiv.org/abs/2606.28531) explains why topic overlap alone cannot establish instructional quality.
