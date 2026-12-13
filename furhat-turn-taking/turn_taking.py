"""
Turn-taking lab: how fast does the robot answer, and can you interrupt it?

Every setting below is a knob you can turn and measure:

  --stream / --no-stream   speak sentence by sentence as the LLM writes, or wait for the full answer
  --barge-in / --no-barge-in   let the user interrupt the robot, or make them wait
  --filler                 say "Hmm, let me think." straight away, before the answer is ready
  --end-speech-timeout S   (furhat mode) seconds of silence before Furhat decides you're done

Modes:
  demo    Type in the terminal. The "robot" prints (or, with --say on macOS, speaks)
          its answer. Type while it's talking to interrupt it. No robot, no Realtime API.
  furhat  Furhat (robot, SDK, or fake_furhat.py) listens and speaks through the Realtime API.

Every turn is appended to turns.csv so you can compare settings.
"""

import argparse
import asyncio
import csv
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(override=True)

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
CHAT_MODEL = os.environ.get("CHAT_MODEL", "llama3.2")
FURHAT_HOST = os.environ.get("FURHAT_HOST", "localhost")
FURHAT_KEY = os.environ.get("FURHAT_KEY", "")

HERE = Path(__file__).parent
DOC = (HERE / "flower_shop.txt").read_text()
SYSTEM = (
    "You are a friendly shop robot. Your answers are spoken aloud: use 2-4 short sentences, "
    "no markdown or lists. Answer only from this information; if it isn't there, say you don't know.\n\n"
    + DOC
)
FILLER = "Hmm, let me think."
GOODBYE = {"bye", "goodbye", "quit", "exit"}
WORDS_PER_SECOND = 2.8  # typical speaking rate, used to simulate speech in demo mode


# ---------- Measuring a turn ----------

class Turn:
    """Timestamps for one question → answer, relative to t0 (the end of the user's question)."""

    def __init__(self, question, settings):
        Turn.count = getattr(Turn, "count", 0) + 1
        self.id = f"t{Turn.count}"             # tags this turn's speech requests
        self.t0 = time.monotonic()
        self.question = question
        self.settings = settings
        self.marks = {}
        self.answer = ""
        self.interrupted = False
        self.stop = threading.Event()      # set on barge-in: stop generating and speaking
        self.finished = False
        self.generating = True             # furhat mode: the LLM is still writing
        self.pending = 0                   # furhat mode: sentences sent but not finished speaking

    def mark(self, name):
        self.marks.setdefault(name, round(time.monotonic() - self.t0, 2))  # keep the first time only

    def report(self):
        m = self.marks
        parts = [f"first token {m.get('first_token', '-')}s",
                 f"first sentence {m.get('first_sentence', '-')}s",
                 f"full answer {m.get('full_answer', '-')}s",
                 f"robot starts talking {m.get('first_speech', '-')}s"]
        if self.settings.get("filler"):
            parts.append(f"answer starts {m.get('first_answer_speech', '-')}s")
        eos = self.settings.get("end_speech_timeout")
        if eos != "" and "first_speech" in m:
            m["user_wait"] = round(eos + m["first_speech"], 2)   # silence the user actually hears
            parts.append(f"user hears silence for ~{m['user_wait']}s")
        if self.interrupted:
            parts.append(f"INTERRUPTED at {m.get('interrupted', '-')}s")
        print("   ⏱  " + " | ".join(parts))
        new = not (HERE / "turns.csv").exists()
        with open(HERE / "turns.csv", "a", newline="") as f:
            w = csv.writer(f)
            cols = ["first_token", "first_sentence", "full_answer", "first_speech", "first_answer_speech", "user_wait", "interrupted"]
            if new:
                w.writerow(["time", *self.settings.keys(), "question", *cols, "answer_words"])
            w.writerow([time.strftime("%H:%M:%S"), *self.settings.values(), self.question,
                        *[m.get(c, "") for c in cols], len(self.answer.split())])


# ---------- The LLM: Ollama, streamed ----------

def generate(question, history, turn, on_sentence, cancel: threading.Event, stream=True):
    """Ask Ollama; call on_sentence(text) for each finished sentence. Stops early if cancel is set."""
    messages = [{"role": "system", "content": SYSTEM}] + history[-6:] + [{"role": "user", "content": question}]
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=json.dumps({"model": CHAT_MODEL, "messages": messages, "stream": stream}).encode(),
        headers={"Content-Type": "application/json"},
    )
    buffer = ""
    with urllib.request.urlopen(req, timeout=120) as resp:
        if not stream:
            turn.answer = json.loads(resp.read())["message"]["content"].strip()
            turn.mark("first_token"); turn.mark("full_answer")
            for s in split_sentences(turn.answer, final=True)[0]:
                turn.mark("first_sentence")
                on_sentence(s)
            return
        for line in resp:                      # one JSON object per line
            if cancel.is_set():
                return
            piece = json.loads(line).get("message", {}).get("content", "")
            if piece:
                turn.mark("first_token")
                turn.answer += piece
                buffer += piece
                done, buffer = split_sentences(buffer)
                for s in done:
                    turn.mark("first_sentence")
                    on_sentence(s)
    turn.mark("full_answer")
    if buffer.strip() and not cancel.is_set():
        turn.mark("first_sentence")
        on_sentence(buffer.strip())


def warm_up():
    """Load the model into memory first, so the first turn isn't slowed by loading (a 'cold start')."""
    t = time.monotonic()
    req = urllib.request.Request(f"{OLLAMA_URL}/api/generate", data=json.dumps({"model": CHAT_MODEL}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=300).read()
    except Exception as e:
        sys.exit(f"Cannot use {CHAT_MODEL} on Ollama at {OLLAMA_URL}: {e}\nIs Ollama running, and did you `ollama pull {CHAT_MODEL}`?")
    print(f"Model {CHAT_MODEL} ready ({time.monotonic() - t:.1f}s to load)")


def split_sentences(text, final=False):
    """Split off complete sentences; return (sentences, leftover)."""
    parts = re.split(r"(?<=[.!?])\s+", text)
    if final:
        return [p.strip() for p in parts if p.strip()], ""
    return [p.strip() for p in parts[:-1] if p.strip()], parts[-1]


# ---------- Mode 1: demo (terminal, no robot) ----------

def run_demo(args, settings):
    say = shutil.which("say") if args.say else None
    sentences: "queue.Queue" = queue.Queue()
    state = {"turn": None}
    history = []

    def busy():
        return state["turn"] is not None and not state["turn"].finished

    def speaker():
        """Speaks queued sentences one at a time, like a robot's speech queue."""
        while True:
            turn, text = sentences.get()
            if text is None:                    # end of this turn
                turn.finished = True
                turn.report()
                continue
            if turn.stop.is_set():
                continue                        # drop what's left after an interruption
            turn.mark("first_speech")
            if text != FILLER:
                turn.mark("first_answer_speech")
            print(f"Robot: {text}")
            if say:
                proc = subprocess.Popen([say, text])
                while proc.poll() is None and not turn.stop.is_set():
                    time.sleep(0.05)
                if proc.poll() is None:
                    proc.terminate()
            else:
                turn.stop.wait(len(text.split()) / WORDS_PER_SECOND)  # pretend to talk

    def start_turn(question):
        turn = Turn(question, settings)
        state["turn"] = turn
        if args.filler:
            sentences.put((turn, FILLER))

        def work():
            try:
                generate(question, history, turn, lambda s: sentences.put((turn, s)), turn.stop, args.stream)
            except Exception as e:
                print(f"(Ollama error: {e})")
            history.extend([{"role": "user", "content": question}, {"role": "assistant", "content": turn.answer}])
            sentences.put((turn, None))
        threading.Thread(target=work, daemon=True).start()

    threading.Thread(target=speaker, daemon=True).start()
    print("Ask about the flower shop. Type while the robot talks to interrupt it. 'bye' to quit.\n")
    while True:
        try:
            question = input().strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not question:
            continue
        if busy():
            if args.barge_in:
                turn = state["turn"]
                turn.interrupted = True
                turn.mark("interrupted")
                turn.stop.set()
                print("   ✋ barge-in: robot stops talking")
            else:
                print("   (barge-in is off: wait for the robot to finish)")
                while busy():
                    time.sleep(0.05)
        if question.lower().strip(".!?") in GOODBYE:
            break
        if not sys.stdin.isatty():
            print(f"You: {question}")             # show piped input
        start_turn(question)
    while busy():
        time.sleep(0.05)
    print("Robot: Goodbye!")


# ---------- Mode 2: furhat (Realtime API) ----------

async def run_furhat(args, settings):
    import websockets

    url = f"ws://{FURHAT_HOST}:9000/v1/events"
    print(f"Connecting to {url} ...")
    async with websockets.connect(url) as ws:
        loop = asyncio.get_running_loop()
        send = lambda event: ws.send(json.dumps(event))
        history, state = [], {"turn": None, "speaking": False, "n": 0}
        done = asyncio.Event()

        if FURHAT_KEY:
            await send({"type": "request.auth", "key": FURHAT_KEY})

        async def speak(turn, text):
            state["n"] += 1
            kind = "filler" if text == FILLER else "answer"
            turn.pending += 1
            await send({"type": "request.speak.text", "text": text, "abort": False,
                        "request_id": f"{turn.id}-{kind}-{state['n']}"})

        async def answer(question):
            turn = Turn(question, settings)
            state["turn"] = turn
            if args.filler:
                await speak(turn, FILLER)

            def on_sentence(s):
                if turn.stop.is_set():
                    return
                print(f"Robot: {s}")
                asyncio.run_coroutine_threadsafe(speak(turn, s), loop)
            try:
                await asyncio.to_thread(generate, question, history, turn, on_sentence, turn.stop, args.stream)
            except Exception as e:
                print(f"(Ollama error: {e})")
            turn.generating = False
            history.extend([{"role": "user", "content": question}, {"role": "assistant", "content": turn.answer}])

        def active(turn):
            """Is the robot still busy with this turn: thinking, or with sentences left to say?"""
            return turn is not None and not turn.stop.is_set() and (turn.generating or turn.pending > 0)

        # Listen continuously. With barge-in, keep listening while the robot talks.
        await send({"type": "request.listen.start", "partial": False, "concat": True,
                    "stop_no_speech": False, "stop_user_end": False,
                    "stop_robot_start": not args.barge_in, "resume_robot_end": True,
                    "no_speech_timeout": 8.0, "end_speech_timeout": args.end_speech_timeout})
        await send({"type": "request.speak.text", "text": "Hi! Ask me about the flower shop.", "abort": False})
        print("Listening. Say 'goodbye' to stop.\n")

        async for raw in ws:
            event = json.loads(raw)
            kind, turn = event.get("type"), state["turn"]
            if kind == "response.auth" and not event.get("access"):
                sys.exit("Furhat refused the key.")
            elif kind == "response.speak.start":
                state["speaking"] = True
                rid = str(event.get("request_id") or "")
                if turn and rid.startswith(turn.id + "-"):     # speech belonging to this turn
                    turn.mark("first_speech")
                    if "-answer-" in rid:
                        turn.mark("first_answer_speech")
            elif kind == "response.speak.end":
                state["speaking"] = False
                if turn and str(event.get("request_id") or "").startswith(turn.id + "-"):
                    turn.pending -= 1
                if done.is_set() and event.get("request_id") in ("bye", None):
                    break
            elif kind == "response.hear.start" and args.barge_in and (
                    state["speaking"] or active(turn)):
                # The user cut in while the robot was talking, between sentences, or still thinking
                await send({"type": "request.speak.stop"})
                if turn:
                    turn.stop.set()
                    turn.interrupted = True
                    turn.mark("interrupted")
                print("   ✋ barge-in: robot stops talking")
            elif kind == "response.hear.end":
                text = (event.get("text") or "").strip()
                if not text:
                    continue
                if turn:
                    turn.stop.set()             # a new question replaces any unfinished answer
                    turn.report()               # close the previous turn
                    state["turn"] = None
                print(f"You: {text}")
                if text.lower().strip(".!?") in GOODBYE:
                    done.set()
                    await send({"type": "request.speak.text", "text": "Goodbye!", "abort": True,
                                "request_id": "bye"})
                    continue
                asyncio.create_task(answer(text))
        if state["turn"]:
            state["turn"].report()


# ---------- Main ----------

def main():
    p = argparse.ArgumentParser(description="Turn-taking lab")
    p.add_argument("--mode", choices=["demo", "furhat"], default="demo")
    p.add_argument("--stream", action=argparse.BooleanOptionalAction, default=True,
                   help="speak sentence by sentence while the LLM writes (default on)")
    p.add_argument("--barge-in", action=argparse.BooleanOptionalAction, default=True,
                   help="let the user interrupt the robot (default on)")
    p.add_argument("--filler", action="store_true", help="say a short filler while thinking")
    p.add_argument("--end-speech-timeout", type=float, default=1.0,
                   help="furhat mode: seconds of silence that end the user's turn (default 1.0)")
    p.add_argument("--say", action="store_true", help="demo mode: speak with macOS `say`")
    args = p.parse_args()

    settings = {"mode": args.mode, "model": CHAT_MODEL, "stream": args.stream, "barge_in": args.barge_in,
                "filler": args.filler, "end_speech_timeout": args.end_speech_timeout if args.mode == "furhat" else ""}
    print("Settings: " + ", ".join(f"{k}={v}" for k, v in settings.items() if v != ""))
    warm_up()
    if args.mode == "demo":
        run_demo(args, settings)
    else:
        try:
            asyncio.run(run_furhat(args, settings))
        except KeyboardInterrupt:
            pass
        except OSError as e:
            sys.exit(f"Cannot reach Furhat at {FURHAT_HOST}:9000 ({e}).")


if __name__ == "__main__":
    main()
