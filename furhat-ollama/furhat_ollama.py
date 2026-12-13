"""
Local RAG for Furhat with Ollama: a small, offline stand-in for Furhat Creator.

The brain (retrieval + answer) runs on Ollama on your own machine.
The body is chosen with --mode:

  demo    (default) Type questions in the terminal; answers are printed and,
          with --say, spoken by your computer. No robot, no Realtime API.
  furhat  Furhat listens and speaks through the Realtime API
          (WebSocket ws://<host>:9000/v1/events).

Run:
  python furhat_ollama.py                       # demo mode, docs/ folder
  python furhat_ollama.py --say                 # demo mode, spoken answers (macOS)
  python furhat_ollama.py --mode furhat         # Furhat on FURHAT_HOST
"""

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from pypdf import PdfReader

load_dotenv(override=True)

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
CHAT_MODEL = os.environ.get("CHAT_MODEL", "llama3.2")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "nomic-embed-text")
FURHAT_HOST = os.environ.get("FURHAT_HOST", "localhost")
FURHAT_KEY = os.environ.get("FURHAT_KEY", "")

GREETING = "Hi! Ask me anything about my documents."
GOODBYE_WORDS = {"bye", "goodbye", "quit", "exit", "stop"}


# ---------- Ollama ----------

def ollama(path, payload, timeout=120):
    req = urllib.request.Request(
        f"{OLLAMA_URL}{path}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        sys.exit(f"Ollama error {e.code} on {path}: {e.read().decode(errors='ignore')}\n"
                 f"Did you run: ollama pull {CHAT_MODEL} && ollama pull {EMBED_MODEL} ?")
    except urllib.error.URLError as e:
        sys.exit(f"Cannot reach Ollama at {OLLAMA_URL} ({e.reason}). Is `ollama serve` running?")


def embed(texts):
    vecs = []
    for i in range(0, len(texts), 32):
        vecs.extend(ollama("/api/embed", {"model": EMBED_MODEL, "input": texts[i:i + 32]})["embeddings"])
    arr = np.array(vecs, dtype=np.float32)
    return arr / np.linalg.norm(arr, axis=1, keepdims=True)  # normalise for cosine


def chat(messages):
    resp = ollama("/api/chat", {"model": CHAT_MODEL, "messages": messages, "stream": False})
    return resp["message"]["content"].strip()


# ---------- RAG ----------

def read_file(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    return path.read_text(encoding="utf-8", errors="ignore")


def split_chunks(text, chunk_size=300, overlap=50):
    words = text.split()
    return [" ".join(words[i:i + chunk_size])
            for i in range(0, len(words), max(1, chunk_size - overlap))]


class Brain:
    """Holds the document index and the recent conversation."""

    def __init__(self, docs_dir: Path, k=4):
        files = sorted(p for p in docs_dir.glob("*") if p.suffix.lower() in {".txt", ".md", ".pdf"})
        if not files:
            sys.exit(f"No .txt, .md or .pdf files in {docs_dir}")
        self.chunks = [{"doc": f.name, "text": c} for f in files for c in split_chunks(read_file(f))]
        print(f"Embedding {len(self.chunks)} chunks from {len(files)} file(s) with {EMBED_MODEL}...")
        self.vectors = embed([c["text"] for c in self.chunks])
        self.k = k
        self.history = []

    def answer(self, question):
        scores = self.vectors @ embed([question])[0]
        best = [self.chunks[i] for i in np.argsort(scores)[::-1][:self.k]]
        context = "\n\n".join(f"[{i+1}] ({c['doc']}) {c['text']}" for i, c in enumerate(best))
        system = (
            "You are a friendly social robot. Your answers are spoken aloud, so keep them "
            "short (2-4 sentences) and conversational, no markdown or lists. "
            "Answer using ONLY the context below. If the answer isn't in the context, say you don't know.\n\n"
            f"Context:\n{context}"
        )
        messages = [{"role": "system", "content": system}] + self.history[-6:] + \
                   [{"role": "user", "content": question}]
        reply = chat(messages)
        self.history += [{"role": "user", "content": question}, {"role": "assistant", "content": reply}]
        return reply, best


def is_goodbye(text):
    return text.strip().lower().strip(".!?") in GOODBYE_WORDS


# ---------- Mode 1: demo (no robot) ----------

def run_demo(brain, say=False):
    speaker = shutil.which("say") if say else None
    if say and not speaker:
        print("(--say needs the macOS `say` command; printing answers only)")

    def out(text):
        print(f"\nRobot: {text}\n")
        if speaker:
            subprocess.run([speaker, text])

    out(GREETING)
    while True:
        try:
            question = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not question:
            continue
        if is_goodbye(question):
            break
        reply, sources = brain.answer(question)
        out(reply)
        print("  sources: " + ", ".join(sorted({c["doc"] for c in sources})))
    out("Goodbye!")


# ---------- Mode 2: furhat (Realtime API) ----------

async def run_furhat(brain):
    import websockets  # only needed in this mode

    url = f"ws://{FURHAT_HOST}:9000/v1/events"
    print(f"Connecting to {url} ...")
    async with websockets.connect(url) as ws:

        async def send(event):
            await ws.send(json.dumps(event))

        async def wait_for(*types):
            """Read events until one of the given types arrives; ignore the rest."""
            while True:
                event = json.loads(await ws.recv())
                if event.get("type") in types:
                    return event

        if FURHAT_KEY:
            await send({"type": "request.auth", "key": FURHAT_KEY})
            auth = await wait_for("response.auth")
            if not auth.get("access"):
                sys.exit("Furhat refused the key (response.auth access=false).")

        async def speak(text):
            print(f"Robot: {text}")
            await send({"type": "request.speak.text", "text": text})
            await wait_for("response.speak.end")

        async def listen():
            await send({"type": "request.listen.start", "stop_user_end": True})
            return (await wait_for("response.hear.end")).get("text", "").strip()

        await speak(GREETING)
        while True:
            question = await listen()
            if not question:          # silence or nothing recognised: listen again
                continue
            print(f"You:   {question}")
            if is_goodbye(question):
                break
            # Ollama is a blocking HTTP call; run it off the event loop
            reply, _ = await asyncio.to_thread(brain.answer, question)
            await speak(reply)
        await speak("Goodbye!")


# ---------- Main ----------

def main():
    parser = argparse.ArgumentParser(description="Local RAG for Furhat with Ollama")
    parser.add_argument("--mode", choices=["demo", "furhat"], default="demo",
                        help="demo: terminal only, no robot (default). furhat: use the Realtime API.")
    parser.add_argument("--docs", default=str(Path(__file__).parent / "docs"),
                        help="Folder of .txt/.md/.pdf files (default: ./docs)")
    parser.add_argument("--say", action="store_true", help="demo mode: speak answers with macOS `say`")
    args = parser.parse_args()

    brain = Brain(Path(args.docs))
    if args.mode == "demo":
        run_demo(brain, say=args.say)
    else:
        try:
            asyncio.run(run_furhat(brain))
        except KeyboardInterrupt:
            pass
        except OSError as e:
            sys.exit(f"Cannot reach Furhat at {FURHAT_HOST}:9000 ({e}). "
                     "Is the Realtime API on, and is your access scope allowed?")


if __name__ == "__main__":
    main()
