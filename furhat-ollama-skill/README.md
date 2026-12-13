# Furhat skill + Ollama: Creator-style RAG, written in Kotlin

This is a Furhat **skill** (a Kotlin program that runs inside FurhatOS) that answers questions from your own documents, with the AI running on **[Ollama](https://ollama.com)**. It is the Kotlin twin of [`../furhat-ollama`](../furhat-ollama), with one big difference:

| | `furhat-ollama` (Python) | `furhat-ollama-skill` (this folder) |
|---|---|---|
| How it controls Furhat | From outside, through the **Realtime API** (WebSocket, port 9000) | From inside, as a **skill**, the same way Creator skills and Furhat's own skills run |
| Uses the Realtime API | Yes | **No** |
| Language | Python | Kotlin (FurhatOS skill library 2.9.3) |
| Runs on | Your computer | The SDK on your computer, or **the robot itself** (upload the `.skill` file) |
| Test without Furhat | Demo mode | Console runner (see below) |

A skill behaves the same way on the virtual Furhat in the SDK and on a real robot, so you can rehearse the whole interaction on your Mac (listening, speaking, gestures and turn-taking) and then deploy the identical `.skill` file to the robot.

> New to Kotlin skills? Start with [the intro to Kotlin skills and the Realtime API](../guides/intro-kotlin-skills-and-realtime-api.md).

> **Status (Dec 13, 2026):** the build and the console test pass. Running on the SDK and on a robot hasn't been tested yet.

> This folder is self-contained (its own Gradle build, config and sample document) so it can be moved to its own repository later.

---

## How it works

### Where everything runs

```mermaid
flowchart LR
    subgraph Furhat["FurhatOS: SDK on your Mac, or the robot"]
        direction TB
        Mic["🎤 Listen<br/>speech recognition"] --> Skill
        Skill["OllamaRag.skill<br/>Kotlin flow + Brain"] --> Say["🗣️ Speak + gestures<br/>virtual or real face"]
    end
    Skill <-->|"HTTP :11434<br/>/api/embed, /api/chat"| O["🦙 Ollama<br/>on your Mac"]
    Docs["📄 docs bundled<br/>in the skill"] --> Skill
```

The skill holds the documents and the RAG code. Each time the user speaks, FurhatOS hands the recognised text to the skill, the skill asks Ollama for an answer, and FurhatOS speaks it.

### The conversation flow

Skills are written as **states**. This one has four, built on the SDK's skill template:

```mermaid
stateDiagram-v2
    [*] --> Init
    Init --> Chat: virtual Furhat, or a user is present
    Init --> Idle: nobody there
    Init --> [*]: Ollama unreachable (says so, then stops)
    Idle --> Chat: user enters
    Chat --> Chat: question → Ollama → spoken answer
    Chat --> Chat: silence → listen again
    Chat --> Idle: "goodbye", or last user leaves
```

- **Init** loads and embeds the documents, then waits for a user. On the virtual Furhat it starts at once, as in the template.
- **Idle** waits for someone to walk up.
- **Chat** greets the user and answers every question from the documents. It inherits from **Parent**, which glances at people arriving and turns to someone else when the current user leaves.

### One question, step by step

```mermaid
sequenceDiagram
    actor You
    participant F as FurhatOS
    participant S as OllamaRag skill
    participant O as Ollama

    F->>You: "Hi! Ask me anything about my documents."
    You->>F: "How much is delivery?"
    F->>S: onResponse (it.text)
    S->>F: gesture Thoughtful
    S->>O: /api/embed (question)
    S->>S: cosine similarity, keep top 4 chunks
    S->>O: /api/chat (context + last turns + question)
    O-->>S: answer
    S->>F: furhat.ask(answer)
    F->>You: speaks the answer, then listens
```

The HTTP calls to Ollama run inside `call { }`, so they don't block FurhatOS while the model thinks.

---

## Project layout

```text
furhat-ollama-skill/
├── build.gradle                 # Gradle build: Kotlin + furhat-commons 2.9.3 + shadow (.skill file)
├── settings.gradle
├── skill.properties             # skill name, main class, language
├── gradlew, gradlew.bat, gradle/  # Gradle wrapper (downloads Gradle 8.10.2 on first run)
└── src/main/
    ├── kotlin/furhatos/app/ollamarag/
    │   ├── main.kt              # OllamaRagSkill: starts the flow
    │   ├── flow/flow.kt         # states: Init, Parent, Idle, Chat
    │   ├── rag/Brain.kt         # Config, Ollama client, chunking + retrieval
    │   └── Console.kt           # test the Brain in a terminal, no FurhatOS
    └── resources/
        ├── ollama.properties    # Ollama URL, models, list of documents
        └── docs/flower_shop.txt # sample document
```

---

## Setup

You need:

- **Java 17 to 23** (built and tested with Java 23; the Gradle version used here doesn't run on newer Java). Check with `java -version`.
- **Ollama** with two models:
  ```bash
  ollama pull llama3.2
  ollama pull nomic-embed-text
  ```
- The **Furhat SDK** (for the virtual Furhat) or a Furhat robot.

You don't need to install Gradle or Kotlin: `./gradlew` downloads what it needs the first time.

### Configure

Edit `src/main/resources/ollama.properties`:

| Setting | Default | Meaning |
|---|---|---|
| `ollama.url` | `http://localhost:11434` | Where the skill finds Ollama |
| `chat.model` | `llama3.2` | Model that writes the answer |
| `embed.model` | `nomic-embed-text` | Model that turns text into vectors |
| `docs` | `flower_shop.txt` | Comma-separated files in `src/main/resources/docs/` (`.txt` or `.md`) |

When running on your Mac you can override any of these with environment variables in capitals, for example `CHAT_MODEL=llama3`.

To use your own documents, copy them into `src/main/resources/docs/`, list them under `docs`, and rebuild. PDFs aren't supported here; convert them to text first.

### Build

```bash
cd furhat-ollama-skill
./gradlew shadowJar
```

This creates `build/libs/OllamaRag.skill`. On Windows use `gradlew.bat shadowJar`.

---

## Run it in three steps

```mermaid
flowchart LR
    A["1. Console<br/>no FurhatOS<br/>tests the Brain"] -->|"answers look right"| B["2. SDK on your Mac<br/>virtual Furhat"]
    B -->|"conversation flows"| C["3. Real robot<br/>upload the .skill"]
```

### 1. Console: test the brain

```bash
java -cp build/libs/OllamaRag.skill furhatos.app.ollamarag.ConsoleKt
```

```text
Embedding [flower_shop.txt] with nomic-embed-text at http://localhost:11434...
Indexed 1 chunks. Ask a question (bye to quit).

You: How much is delivery?
Robot: Same-day delivery is a flat fee of 8 euros, as long as you place your order before 1pm and you're within 10 km of the shop.
```

(Answers vary by model.)

### 2. SDK: the virtual Furhat on your Mac

1. Start the Furhat SDK and open the virtual Furhat.
2. **Stop any other running skill**, such as a Creator skill. Two skills would both listen and answer.
3. Run the skill against the SDK, either way:
   - from a terminal: `java -jar build/libs/OllamaRag.skill`
   - or open this folder in IntelliJ IDEA and run `main` in `main.kt`.
4. The virtual Furhat says hello. Talk to it through your Mac's microphone; say "goodbye" to end.

The skill connects to the SDK on the same Mac by itself; no Realtime API and no network settings are involved.

Ollama answers locally, but the SDK's speech recognition may use a cloud speech service, so this setup isn't fully offline.

### 3. The real robot

The same `.skill` file runs on the robot, but the skill then runs **on the robot**, so `localhost` no longer means your Mac:

```mermaid
flowchart LR
    subgraph Robot["Furhat robot"]
        S["OllamaRag.skill"]
    end
    subgraph Mac["Your Mac (same network)"]
        O["Ollama :11434<br/>OLLAMA_HOST=0.0.0.0"]
    end
    S -->|"http://MAC_IP:11434"| O
```

1. On the Mac, make Ollama accept network connections: start it with `OLLAMA_HOST=0.0.0.0 ollama serve` (or set that variable for the Ollama app), and allow incoming connections on port 11434 in the macOS firewall.
2. In `ollama.properties`, set `ollama.url = http://<your Mac's IP>:11434`, then rebuild.
3. Open the robot's web interface and upload `build/libs/OllamaRag.skill` as a skill, then start it.

Only open Ollama to the network you trust: anyone who can reach port 11434 can use your models.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Furhat says "I can't reach my Ollama brain" | Ollama isn't running, or `ollama.url` is wrong. On the robot it must be your Mac's IP, not `localhost`. |
| `Ollama 404 ... model ... not found` | Run the two `ollama pull` commands, or change `chat.model` / `embed.model`. |
| Two voices answer | Another skill (e.g. Creator) is still running. Stop it in the SDK or robot web interface. |
| The robot pauses a long time | Use a smaller `chat.model`, or run Ollama on a machine with a GPU. |
| Build fails with an old Gradle or Java error | Use `./gradlew` (Gradle 8.10.2), not an older Gradle installed on your system. |

## Notes for developers

- **Changes from the SDK template:** the SDK 2.9.3 skill template builds with Gradle 6.9.4, which doesn't run on Java 17 or newer. This project uses Gradle 8.10.2 and Shadow 8.1.1, and still compiles to Java 8 bytecode with Kotlin 1.8 against `furhat-commons:2.9.3`.
- **JSON:** `furhat-commons` pins `org.json:json:20180130`, so the build uses that exact version.
- **Ideas to extend:** stream the Ollama answer and speak it sentence by sentence; add `onResponse<Yes>`/`onResponse<No>` follow-ups; load documents from a folder on the robot instead of bundling them.
