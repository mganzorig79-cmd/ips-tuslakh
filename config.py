"""Тохиргоо: бүх утгыг .env файл болон орчны хувьсагчаас уншина."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# Түлхүүрийг зөвхөн .env-ээс уншина. Кодонд хэзээ ч бичихгүй.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# PORT орчны хувьсагч байхгүй бол 3000 ашиглана.
PORT = int(os.getenv("PORT", "3000"))

PUBLIC_DIR = BASE_DIR / "public"

# Gemini загварын нэр (.env-д GEMINI_MODEL=... гэж өөрчилж болно)
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

# Эрсдэлийн загварын файл (.env-д RISK_MODEL_PATH=... гэж өөрчилж болно)
RISK_MODEL_PATH = Path(os.getenv("RISK_MODEL_PATH", BASE_DIR / "risk_model.joblib"))

# RAG (баримт бичгээс хариулах)
EMBED_MODEL = os.getenv("EMBED_MODEL", "gemini-embedding-001")
DATA_DIR = BASE_DIR / "data"
DOCS_DIR = DATA_DIR / "docs"
SOURCES_CSV = DATA_DIR / "sources.csv"
CHROMA_DIR = DATA_DIR / "chroma"

# Gemini-ийн нэг хүсэлтийг хамгийн ихдээ хэдэн миллисекунд хүлээх вэ
GEMINI_TIMEOUT_MS = int(os.getenv("GEMINI_TIMEOUT_MS", "30000"))
# Үндсэн загвар 503/504 өгвөл ашиглах загвар
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.7-flash")

# Demo горим: true бол Gemini-г огт дуудахгүй, бэлэн/кэш/түлхүүр үгийн хариулт буцаана
DEMO_MODE = os.getenv("DEMO_MODE", "false").strip().lower() in ("1", "true", "yes", "on")
DEMO_RESPONSES = DATA_DIR / "demo_responses.json"

# Хэрэглэгчийн текстийн дээд урт (тэмдэгт)
MAX_TEXT_CHARS = 2000
