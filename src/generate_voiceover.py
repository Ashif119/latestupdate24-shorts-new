import asyncio
import json
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parent.parent
SCRIPT_FILE = ROOT / "output" / "draft_script.json"
OUTPUT_FILE = ROOT / "output" / "voiceover.mp3"

VOICE = "hi-IN-SwaraNeural"
RATE = "-5%"


async def main():
    if not SCRIPT_FILE.exists():
        raise FileNotFoundError(
            f"Script not found: {SCRIPT_FILE}. Generate a draft first."
        )

    data = json.loads(SCRIPT_FILE.read_text(encoding="utf-8"))
    narration = data.get("narration")

    if not isinstance(narration, str) or not narration.strip():
        raise ValueError("Script narration is empty. Voiceover was not generated.")

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    print(f"Voice: {VOICE}")
    print(f"Text length: {len(narration)} characters")
    print("Generating Hindi voiceover...")

    communicate = edge_tts.Communicate(
        text=narration,
        voice=VOICE,
        rate=RATE,
    )
    await communicate.save(str(OUTPUT_FILE))

    if not OUTPUT_FILE.exists() or OUTPUT_FILE.stat().st_size == 0:
        raise RuntimeError("Voiceover file was not created correctly.")

    print(f"Voiceover saved: {OUTPUT_FILE}")
    print(f"File size: {OUTPUT_FILE.stat().st_size:,} bytes")


if __name__ == "__main__":
    asyncio.run(main())
