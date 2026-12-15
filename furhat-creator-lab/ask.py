"""Try the Creator character without a robot, using a local model in Ollama.

    python3 ask.py                     # chat with the character
    python3 ask.py --test              # ask the demo questions
    python3 ask.py --model llama3.2    # use another model

It sends character-description.txt and creator-knowledge.txt as the system
prompt, which is close to what Furhat Creator does with them.
"""
import argparse
import json
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
DEMO = [
    "What can you tell me about?",
    "Do companion robots really reduce loneliness?",
    "Will robots replace teachers?",
    "Can robots help children with autism?",
    "Have robots been used as companions in space?",
    "What's the weather tomorrow?",
]


def ask(url, model, messages):
    body = json.dumps({"model": model, "messages": messages, "stream": False,
                       "options": {"num_ctx": 8192, "temperature": 0.3}}).encode()
    req = urllib.request.Request(url + "/api/chat", body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.load(r)["message"]["content"].strip()
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Ollama error: {e.read().decode()}\nTry: ollama pull {model}")
    except urllib.error.URLError:
        raise SystemExit(f"Can't reach Ollama at {url}. Is it running?")


def main():
    p = argparse.ArgumentParser(description="Try the Creator character with a local model.")
    p.add_argument("--model", default="gemma3")
    p.add_argument("--url", default="http://localhost:11434")
    p.add_argument("--test", action="store_true", help="ask the demo questions and stop")
    a = p.parse_args()

    prompt = "\n".join((HERE / f).read_text() for f in ("character-description.txt", "creator-knowledge.txt"))
    print(f"Prompt: {len(prompt)} characters. Creator 1.2.2 allows 10,000, including the conversation.\n")
    system = {"role": "system", "content": prompt}

    if a.test:
        for q in DEMO:
            print(f"You:   {q}\nRobin: {ask(a.url, a.model, [system, {'role': 'user', 'content': q}])}\n", flush=True)
        return

    history = []
    print("Ask a question, or press Enter on an empty line to stop.")
    while True:
        try:
            q = input("You:   ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not q:
            break
        history.append({"role": "user", "content": q})
        answer = ask(a.url, a.model, [system] + history[-9:])
        history.append({"role": "assistant", "content": answer})
        print(f"Robin: {answer}\n")


if __name__ == "__main__":
    main()
