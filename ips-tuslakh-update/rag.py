"""RAG: Chroma-оос хамгийн ойр хэсгүүдийг олж, зөвхөн тэдгээрээс Gemini-ээр хариулна."""
import json

import chromadb
from google import genai
from google.genai import types

import config
import llm
import extract

COLLECTION = "ips_docs"
TOP_K = 4
NOT_FOUND = "Мэдээлэл олдсонгүй"
# Хамгийн ойр хэсгийн cosine төстэй байдал (1 − зай) үүнээс бага бол LLM дуудахгүй, шууд «олдсонгүй».
# eval/rag_questions.csv-ийн 18 эерэг асуултын хамгийн бага оноо 0.658 тул 0.65 — эерэгийг алдахгүй.
# Анхаар: 2 сөрөг асуулт (0.666, 0.716) үүнээс дээгүүр тул тэднийг LLM-ийн prompt дүрэм таслана.
SIM_MIN = 0.65


class RagError(Exception):
    pass


def client(attempts: int | None = None) -> genai.Client:
    if not config.GEMINI_API_KEY:
        raise RagError("GEMINI_API_KEY тохируулаагүй байна (.env файлыг шалгана уу).")
    http = types.HttpOptions(
        timeout=config.GEMINI_TIMEOUT_MS,  # хариу ирэхгүй бол үүрд хүлээхгүй
        retry_options=types.HttpRetryOptions(attempts=attempts) if attempts else None,
    )
    return genai.Client(api_key=config.GEMINI_API_KEY, http_options=http)


def collection():
    db = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
    return db.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})


def embed(texts: list[str], task: str, attempts: int | None = None) -> list[list[float]]:
    """task: RETRIEVAL_DOCUMENT (баримт) эсвэл RETRIEVAL_QUERY (асуулт)."""
    c = client(attempts)  # хувьсагчид хадгална — эс бөгөөс хүсэлтээс өмнө хаагдана
    r = c.models.embed_content(
        model=config.EMBED_MODEL, contents=texts,
        config=types.EmbedContentConfig(task_type=task),
    )
    if len(r.embeddings) != len(texts):
        raise RagError(f"{len(texts)} текстэд {len(r.embeddings)} вектор ирлээ — EMBED_MODEL-ийг шалгана уу.")
    return [e.values for e in r.embeddings]


def index_status(n_stored: int) -> dict:
    """build_index.py-ийн бичсэн data/index_status.json-оос индекс бүрэн эсэхийг уншина."""
    path = config.DATA_DIR / "index_status.json"
    if not path.exists():
        return {"хэсэг": n_stored}
    st = json.loads(path.read_text(encoding="utf-8"))
    partial = [f for f, v in st["файлууд"].items() if v["хадгалсан"] < v["нийт"]]
    return {"хэсэг": n_stored, "нийт": st["нийт"], "бүрэн": n_stored >= st["нийт"],
            "дутуу_файлууд": partial}


def cite(meta: dict) -> str:
    p1, p2 = meta["page_start"], meta["page_end"]
    pages = f"х. {p1}" if p1 == p2 else f"х. {p1}–{p2}"
    src = f" — {meta['source']}" if meta.get("source") else ""
    return f"{meta['file']}, {pages}{src}"


PROMPT = """Та IPS туслахын санхүүгийн мэдээллийн туслах. Доорх эх сурвалжийн хэсгүүдийг л ашиглан
хэрэглэгчийн асуултад энгийн монгол хэлээр, «Та» гэж хандаж хариулна.

Дүрэм:
- ЗӨВХӨН доорх хэсгүүдэд байгаа мэдээллийг ашигла. Өөрийн мэдлэгээс юу ч бүү нэм.
- Хариулт хэсгүүдэд байхгүй бол "хариулт" талбарт яг "{not_found}" гэж бич, "ашигласан" хоосон.
- "ашигласан" талбарт хариултад ашигласан хэсгийн дугааруудыг бич (жишээ нь [1, 3]).
- Зөвлөгөө өгөхгүй, «баталгаатай ашиг» гэж хэзээ ч бүү бич.

Эх сурвалжийн хэсгүүд:
{context}

Асуулт: {question}
"""




def similarity(dist: float) -> float:
    return 1 - dist  # Chroma cosine зай → төстэй байдал


def search(question: str, k: int = TOP_K, attempts: int | None = None):
    """Зөвхөн embedding хайлт (хариулт үүсгэх квот зарцуулахгүй). → (col, n, docs, metas, dists)"""
    col = collection()
    n = col.count()
    if n == 0:
        raise RagError("Индекс хоосон байна. Эхлээд build_index.py-г ажиллуулна уу.")
    q_vec = embed([question], "RETRIEVAL_QUERY", attempts)[0]
    hits = col.query(query_embeddings=[q_vec], n_results=min(k, n))  # бүрэн бус индекст ч ажиллана
    return col, n, hits["documents"][0], hits["metadatas"][0], hits["distances"][0]


def hit_list(metas, dists) -> list[dict]:
    return [{"дугаар": i, "файл": m["file"], "эх": cite(m), "зай": round(d, 4), "оноо": round(similarity(d), 4)}
            for i, (m, d) in enumerate(zip(metas, dists), 1)]


def not_found(n: int, metas, dists) -> dict:
    return {"хариулт": NOT_FOUND, "олдсон": False, "эх_сурвалж": [], "иш_татсан_файл": [],
            "индекс": index_status(n), "хайлтын_хэсгүүд": hit_list(metas, dists), "босгоос_доош": True}


def ask(question: str, attempts: int | None = None) -> dict:
    question, _ = extract.redact(question)  # хувийн мэдээллийг Gemini руу илгээхгүй
    col, n, docs, metas, dists = search(question, TOP_K, attempts)
    if not dists or similarity(dists[0]) < SIM_MIN:
        return not_found(n, metas, dists)  # LLM дуудахгүй — хариулт үүсгэх квот зарцуулахгүй

    context = "\n\n".join(f"[{i}] ({cite(m)})\n{d}" for i, (d, m) in enumerate(zip(docs, metas), 1))
    c = client(attempts)
    resp = llm.generate(
        c, PROMPT.format(not_found=NOT_FOUND, context=context, question=question),
        fallback=attempts is None,
        temperature=0,
        response_mime_type="application/json",
        response_schema={"type": "object", "required": ["хариулт", "ашигласан"], "properties": {
            "хариулт": {"type": "string"},
            "ашигласан": {"type": "array", "items": {"type": "integer"}}}},
    )
    data = json.loads(resp.text)
    answer = data["хариулт"].strip()
    used = sorted({i for i in data.get("ашигласан", []) if 1 <= i <= len(metas)})

    found = NOT_FOUND not in answer and bool(used)
    sources = list(dict.fromkeys(cite(metas[i - 1]) for i in used)) if found else []
    if not found:
        answer = NOT_FOUND
    final = answer + ("\n\nЭх сурвалж: " + "; ".join(sources) if sources else "")
    return {
        "хариулт": final,
        "олдсон": found,
        "эх_сурвалж": sources,
        "иш_татсан_файл": list(dict.fromkeys(metas[i - 1]["file"] for i in used)) if found else [],
        "индекс": index_status(n),
        "хайлтын_хэсгүүд": hit_list(metas, dists),
    }
