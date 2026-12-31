"""Central settings. Everything can be overridden with environment variables
(GitHub Actions: Settings -> Secrets and variables -> Actions)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
STATE_FILE = ROOT / "state" / "processed.json"
CACHE_DIR = Path(os.getenv("SHORTS_CACHE", str(Path.home() / ".cache" / "shorts-tts")))

W, H, FPS = 1080, 1920, 30

SITE_URL = os.getenv("SITE_URL", "https://latestupdate24.com").rstrip("/")
BRAND_NAME = os.getenv("BRAND_NAME", "Latest Update 24")
BRAND_HANDLE_SPOKEN = os.getenv("BRAND_HANDLE_SPOKEN", "Latest Update 24")

# --- script generation: Claude (ANTHROPIC_API_KEY) or Gemini (GEMINI_API_KEY) ---
# LLM_PROVIDER: auto = Anthropic if its key is set, otherwise Gemini
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "auto")   # auto | anthropic | gemini
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")  # check ai.google.dev/gemini-api/docs/pricing for current names

# --- voice ---
TTS_ENGINE = os.getenv("TTS_ENGINE", "auto")            # auto | edge | piper
EDGE_VOICE = os.getenv("EDGE_VOICE", "hi-IN-SwaraNeural")  # or hi-IN-MadhurNeural (male)
EDGE_RATE = os.getenv("EDGE_RATE", "+8%")
PIPER_VOICE = os.getenv("PIPER_VOICE", "priyamvada")    # priyamvada | pratham | rohan
PIPER_LENGTH_SCALE = float(os.getenv("PIPER_LENGTH_SCALE", "0.85"))

# --- article selection ---
MAX_AGE_DAYS = float(os.getenv("MAX_AGE_DAYS", "3"))

# --- YouTube ---
YT_PRIVACY = os.getenv("YT_PRIVACY", "private")         # private | unlisted | public
YT_CATEGORY_ID = os.getenv("YT_CATEGORY_ID", "25")      # 25 = News & Politics, 27 = Education

# --- real footage (stock clips + screen recordings) ---
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")
FOOTAGE = os.getenv("FOOTAGE", "1") != "0"                 # 0 = graphics only, like before
SCREEN_RECORD = os.getenv("SCREEN_RECORD", "1") != "0"     # needs playwright + chromium
CUT_EVERY = float(os.getenv("CUT_EVERY", "3.5"))           # seconds between cuts on footage scenes
