# Furhat + Ollama: a local stand-in for Creator

This is a small Python app that answers questions from your own documents. It works like a Furhat Creator skill, except the AI runs on **your own machine with [Ollama](https://ollama.com)**: no OpenAI key, no token costs, and your documents stay on your machine.

It runs in two modes:

| Mode | Command | Needs | Use it for |
|---|---|---|---|
| **Demo** (default) | `python furhat_ollama.py` | Ollama only | Building and testing the RAG side, and classroom demos without a robot. **Does not use the Realtime API.** |
| **Furhat** | `python furhat_ollama.py --mode furhat` | Ollama, plus a Furhat robot or SDK with the Realtime API enabled | The real thing: Furhat listens, your code thinks, Furhat answers out loud |

The Realtime API has a cost, so do all your development in demo mode and switch to Furhat mode only for the final run. The RAG code (`Brain` in `furhat_ollama.py`) is the same in both modes, so what works in demo mode works on the robot.

> This folder is self-contained (its own requirements, `.env` and sample docs) so it can be moved to its own repository later. It does not use any files from the parent `furhat-rag` project.

---

## How it works

### Brain and body

Ollama is the **brain**: it finds the relevant chunks and writes the answer. The **body** listens and speaks. In demo mode the body is your terminal; in Furhat mode it is the robot, reached through the Realtime API.

```mermaid
flowchart LR
    subgraph Brain["Brain: same in both modes"]
        D["📄 docs/<br/>.txt .md .pdf"] --> C["Split into ~300-word chunks"]
        C --> E["Ollama /api/embed<br/>nomic-embed-text"]
        E --> I[("In-memory index")]
        Q["Question"] --> R["Top 4 similar chunks"]
        I --> R
        R --> L["Ollama /api/chat<br/>llama3.2"]
        L --> A["Answer"]
    end

    subgraph Demo["--mode demo (free)"]
        K["⌨️ Type in terminal"] --> Q
        A --> P["🖥️ Print, or speak with macOS say"]
    end

    subgraph Furhat["--mode furhat (Realtime API)"]
        M["🎤 Furhat hears you<br/>response.hear.end"] --> Q
        A --> S["🗣️ Furhat speaks<br/>request.speak.text"]
    end
```

### What replaces what

Compared with Creator and with `app.py` in the parent project:

| Job | Furhat Creator | `app.py` (parent project) | This app, demo mode | This app, Furhat mode |
|---|---|---|---|---|
| Hear the user | Robot | Browser mic + OpenAI transcribe | Keyboard | Robot, via Realtime API |
| Retrieve | Cloud | OpenAI embeddings | Ollama | Ollama |
| Answer | Cloud LLM | `gpt-4o-mini` | Ollama | Ollama |
| Speak | Robot | OpenAI TTS + avatar | Terminal / `say` | Robot, via Realtime API |
| Runs where | Furhat cloud + robot | Your machine + OpenAI | Your machine | Your machine + robot |

### One turn in Furhat mode

The app talks to the robot with plain JSON events over a WebSocket. It uses only four requests:

```mermaid
sequenceDiagram
    actor You
    participant F as Furhat<br/>(robot or SDK)
    participant App as furhat_ollama.py
    participant O as Ollama

    App->>F: connect ws://FURHAT_HOST:9000/v1/events
    opt FURHAT_KEY is set
        App->>F: request.auth {key}
        F-->>App: response.auth {access: true}
    end
    App->>F: request.speak.text "Hi! Ask me anything..."
    F-->>App: response.speak.end
    loop every question
        App->>F: request.listen.start {stop_user_end: true}
        You->>F: "When are you open on weekends?"
        F-->>App: response.hear.end {text}
        App->>O: /api/embed (question)
        App->>App: cosine similarity, keep top 4
        App->>O: /api/chat (context + history + question)
        O-->>App: answer
        App->>F: request.speak.text {answer}
        F-->>App: response.speak.end
    end
    Note over You,App: Say "goodbye" (or press Ctrl+C) to stop
```

If Furhat hears nothing, the app simply listens again.

---

## Setup

You need **Python 3.10+** and **Ollama**.

### 1. Install Ollama and pull the models

Install Ollama from <https://ollama.com/download>, then:

```bash
ollama pull llama3.2
ollama pull nomic-embed-text
```

Ollama runs in the background at `http://localhost:11434`. On Linux, start it with `ollama serve` if it isn't running.

`llama3.2` (3B) answers quickly on a laptop. A bigger model gives better answers but makes the robot pause longer before it speaks.

### 2. Install the app

macOS / Linux:

```bash
cd furhat-ollama
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Windows PowerShell:

```powershell
cd furhat-ollama
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

The defaults in `.env` work for demo mode; you only need to edit it for Furhat mode or other models.

| Setting | Default | Meaning |
|---|---|---|
| `OLLAMA_URL` | `http://localhost:11434` | Where Ollama runs |
| `CHAT_MODEL` | `llama3.2` | Model that writes the answer |
| `EMBED_MODEL` | `nomic-embed-text` | Model that turns text into vectors |
| `FURHAT_HOST` | `localhost` | Furhat mode: IP of the robot, or `localhost` for the SDK on this machine |
| `FURHAT_KEY` | (empty) | Furhat mode: the key, if the API requires authentication |

### 3. Add your documents

Put `.txt`, `.md` or `.pdf` files in `docs/` (a sample, `flower_shop.txt`, is already there), or point to another folder with `--docs path/to/folder`. The index is rebuilt every time the app starts.

---

## Run demo mode

```bash
python furhat_ollama.py
```

Example session (wording varies by model):

```text
Embedding 1 chunks from 1 file(s) with nomic-embed-text...

Robot: Hi! Ask me anything about my documents.

You: When are you open on weekends?

Robot: We're open on weekends from 10am to 4pm!

  sources: flower_shop.txt
You: bye
```

On macOS, add `--say` to hear the answers through your speakers:

```bash
python furhat_ollama.py --say
```

Type `bye`, `quit` or press Ctrl+C to stop.

---

## Run Furhat mode

```mermaid
flowchart TD
    S{"Where is Furhat?"} -->|"SDK / virtual Furhat<br/>on this machine"| L["FURHAT_HOST=localhost<br/>Works with default access settings"]
    S -->|"Physical robot<br/>on the same network"| N["FURHAT_HOST=robot IP<br/>Web interface: Realtime API,<br/>Local network = Enabled with authentication"]
    N --> K["Copy the key into FURHAT_KEY"]
    L --> R["python furhat_ollama.py --mode furhat"]
    K --> R
```

1. Start the Furhat SDK, or power on the robot.
2. Make sure the Realtime API is enabled (on the robot or SDK's port 9000). By default it accepts **only clients on the same machine**:
   - **SDK on your laptop:** leave `FURHAT_HOST=localhost`.
   - **Physical robot:** in the robot's web interface, set **Local network** access to **Enabled with authentication**, put the robot's IP in `FURHAT_HOST`, and put the key in `FURHAT_KEY`. Avoid "Enabled without authentication": anyone on the network could then make the robot speak or stream its camera and microphone.
3. Run:

   ```bash
   python furhat_ollama.py --mode furhat
   ```

4. Furhat greets you. Ask a question, and wait for the answer. Say "goodbye" to end.

Tip: open `http://FURHAT_HOST:9000/` in a browser to try the Realtime API playground before running the app.

---

## Troubleshooting

| Message | Fix |
|---|---|
| `Cannot reach Ollama at http://localhost:11434` | Start Ollama (open the app, or `ollama serve`). |
| `Ollama error 404 ... ollama pull ...` | The model isn't downloaded; run the two `ollama pull` commands. |
| `Cannot reach Furhat at ...:9000` | Check `FURHAT_HOST`, that the SDK or robot is running, that the Realtime API is on, and that its access scope allows your machine. |
| `Furhat refused the key` | `FURHAT_KEY` doesn't match the key in the web interface. |
| Robot answers slowly | Use a smaller `CHAT_MODEL`, or run Ollama on a machine with a GPU. |
| Answers ignore the documents | Check the `sources:` line in demo mode; add or split documents so the answer is in one chunk. |

## Files

```text
furhat-ollama/
├── furhat_ollama.py   # the app: Brain (RAG) + demo mode + Furhat mode
├── requirements.txt   # numpy, pypdf, python-dotenv, websockets
├── .env.example       # template for your settings
├── docs/
│   └── flower_shop.txt
└── README.md
```

## Ideas to extend

- Make Furhat nod or smile while it thinks, with a `request.gesture.start` before calling Ollama.
- Stream the Ollama answer and speak it sentence by sentence to cut the pause.
- Save the index to disk so large PDFs aren't embedded on every start.
