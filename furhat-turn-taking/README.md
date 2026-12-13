# Lab: Turn-taking with Furhat

**Why does talking to a robot feel awkward?** Usually not because of *what* it says, but *when*: it pauses too long, it talks over you, or it won't stop when you interrupt. In this lab you measure a robot's timing, change one setting at a time, and see what each one fixes or breaks.

You'll work with four knobs:

| Knob | Flag | Question it answers |
|---|---|---|
| Streaming | `--stream` / `--no-stream` | Should the robot start speaking before the whole answer is written? |
| Filler | `--filler` | Does "Hmm, let me think." make the wait feel shorter? |
| Barge-in | `--barge-in` / `--no-barge-in` | Can the user interrupt the robot? |
| End-of-speech timeout | `--end-speech-timeout 0.5` | How long a silence means "the user has finished"? |

The answers come from a local LLM on [Ollama](https://ollama.com), using a small flower-shop text (`flower_shop.txt`) as its knowledge.

> New to Furhat programming? Read [the intro to Kotlin skills and the Realtime API](../guides/intro-kotlin-skills-and-realtime-api.md) first. This lab uses the Realtime API, like [`../furhat-ollama`](../furhat-ollama).

---

## Background

### Turn-taking in four steps

Every exchange goes through the same steps, and each one adds delay:

```mermaid
flowchart LR
    A["🗣️ User speaks"] --> B["🤫 Silence<br/>end-of-speech timeout"]
    B --> C["📝 Speech recognised<br/>response.hear.end"]
    C --> D["🦙 LLM writes<br/>first token → first sentence → full answer"]
    D --> E["🔊 Robot speaks<br/>response.speak.start"]
```

The **user's wait** is everything between the moment they stop talking and the moment the robot starts. In normal conversation between people, that gap is usually well under a second. Most robots are much slower.

### Streaming: start talking sooner

Without streaming, the robot waits for the **full answer** before it speaks. With streaming, it speaks the **first sentence** as soon as it is written, while the LLM keeps working on the rest.

```mermaid
gantt
    title One answer, blocking vs streaming (seconds after the question)
    dateFormat X
    axisFormat %S
    section Blocking
    LLM writes full answer :a1, 0, 5s
    Robot speaks           :a2, after a1, 8s
    section Streaming
    LLM writes sentence 1  :b1, 0, 1s
    Robot speaks           :b2, after b1, 8s
    LLM writes the rest    :b3, after b1, 4s
```

### Barge-in: letting the user interrupt

With **barge-in**, Furhat keeps listening while it talks. When the user starts speaking (`response.hear.start`), your code stops the robot (`request.speak.stop`) and drops the rest of the answer:

```mermaid
sequenceDiagram
    actor U as User
    participant F as Furhat
    participant App as turn_taking.py
    participant O as Ollama
    App->>F: request.speak.text "Same-day delivery is..."
    F-->>App: response.speak.start
    U->>F: "Sorry, when are you open?"
    F-->>App: response.hear.start
    App->>F: request.speak.stop
    App->>O: (stop reading the answer)
    F-->>App: response.speak.end {aborted: true}
    F-->>App: response.hear.end {text: "Sorry, when are you open?"}
    App->>O: new question
```

Without barge-in (`stop_robot_start: true`), Furhat stops listening while it talks, so anything the user says then is **lost**, and they have to repeat it.

Barge-in has a cost: if the robot hears **its own voice**, or a cough, or an "mm-hm", it may stop for no reason.

---

## Setup

You need Python 3.10+ and Ollama:

```bash
ollama pull llama3.2

cd furhat-turn-taking
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env               # Windows: Copy-Item .env.example .env
```

To use another model, set `CHAT_MODEL` in `.env`, for example `CHAT_MODEL=llama3`.

## Three ways to run the lab

```mermaid
flowchart LR
    A["1. Demo mode<br/>terminal only"] --> B["2. Fake Furhat<br/>fake_furhat.py"]
    B --> C["3. SDK or robot<br/>real speech"]
```

| Way | Command | Needs | Good for |
|---|---|---|---|
| **1. Demo** | `python turn_taking.py` | Ollama | Streaming, filler, barge-in (type while the robot "talks") |
| **2. Fake Furhat** | `python fake_furhat.py`, then in a second terminal `python turn_taking.py --mode furhat` | Ollama | Everything, including the end-of-speech timeout, with the real Realtime API messages. A scripted user talks; no microphone. |
| **3. SDK or robot** | Start the SDK or robot, then `python turn_taking.py --mode furhat` | Ollama + Furhat with the Realtime API | Feeling the difference yourself, with real speech recognition |

Ways 1 and 2 don't use the Realtime API, so do most of the lab there and use the SDK or robot for the final experiments. For a robot, set `FURHAT_HOST` and `FURHAT_KEY` in `.env`, as in [`../furhat-ollama`](../furhat-ollama/README.md#run-furhat-mode).

### What the output means

After every answer the app prints one line of timings, measured from the end of the user's question:

```text
⏱  first token 0.11s | first sentence 0.4s | full answer 4.63s | robot starts talking 0.4s | INTERRUPTED at 4.91s
```

| Timing | Meaning |
|---|---|
| first token | The LLM produced its first word piece |
| first sentence | The first complete sentence is ready to speak |
| full answer | The LLM finished |
| robot starts talking | The robot started speaking anything, including a filler |
| answer starts | (with `--filler`) The robot started speaking the actual answer |
| user hears silence | (Furhat mode) end-of-speech timeout + time until the robot speaks |
| INTERRUPTED at | The user barged in at this time |

Every turn is also added to **`turns.csv`** with its settings, so you can compare runs.

On startup the app loads the model and prints how long that took. A model that isn't in memory yet (a **cold start**) can add several seconds to the first answer; Ollama unloads a model after about 5 minutes of no use.

### Demo mode

```bash
python turn_taking.py            # add --say on macOS to hear the answers
```

Type a question and press Enter. While the robot is "talking" (it prints sentences at speaking speed, about 3 words a second), type another question to interrupt it.

### Fake Furhat

```bash
# terminal 1
python fake_furhat.py
# terminal 2
python turn_taking.py --mode furhat
```

The fake prints every Realtime API event in both directions, and plays this scripted user:

1. Asks a long question when the robot is quiet.
2. Interrupts 1.5 seconds after the robot starts answering.
3. Says goodbye.

Write your own script as `when:text` lines:

```bash
python fake_furhat.py "idle:Do you deliver?" "interrupt:Wait, how much does it cost?" "idle:goodbye"
```

Restart `fake_furhat.py` before each run. Its timings for speech recognition are simulated, not measured.

---

## Experiments

Run each experiment, fill in the table, and answer the questions. Change **one setting at a time**. Use the same questions for each run so the numbers are comparable.

### Experiment 1: Blocking vs streaming

```bash
python turn_taking.py --no-stream
python turn_taking.py --stream
```

Ask a short question ("When are you open on weekends?") and a long one ("Tell me everything about delivery, roses and tulips.").

| Question | Setting | first sentence | full answer | robot starts talking |
|---|---|---|---|---|
| short | `--no-stream` | | | |
| short | `--stream` | | | |
| long | `--no-stream` | | | |
| long | `--stream` | | | |

- For which question does streaming help most? Why?
- What could go wrong if the robot speaks a sentence that the LLM would have corrected later?

### Experiment 2: Model size

Repeat Experiment 1 with a smaller and a bigger model (for example `CHAT_MODEL=llama3.2` and `CHAT_MODEL=llama3` in `.env`).

- How do "first token" and "full answer" change?
- Is a better answer worth a longer wait? Where would you draw the line for a shop robot?

### Experiment 3: Filler

```bash
python turn_taking.py --filler
```

| Setting | robot starts talking | answer starts |
|---|---|---|
| no filler | | |
| `--filler` | | |

- The filler makes the robot start talking at once, but look at "answer starts": is it earlier or later than without a filler? Why? (Hint: the robot speaks one thing at a time.)
- When would a filler help, and when does it just get annoying? Try asking five questions in a row.

### Experiment 4: Barge-in

In demo mode, type a second question while the robot is still answering the first. In Furhat mode, use the fake's `interrupt:` line, or interrupt the SDK or robot yourself.

```bash
python turn_taking.py --barge-in
python turn_taking.py --no-barge-in
```

- With `--no-barge-in` and the fake Furhat, what happens to the user's interruption? (Read the fake's log.) How long until they're answered?
- **On the SDK or robot only:** with barge-in on, does the robot ever stop because it heard itself, a cough, or "mm-hm"? How could you tell a real interruption from noise? (Ideas: ignore very short sounds, only stop on a few words, use `response.hear.partial`.)

### Experiment 5: End-of-speech timeout (Furhat mode)

```bash
python turn_taking.py --mode furhat --end-speech-timeout 0.5
python turn_taking.py --mode furhat --end-speech-timeout 1.0
python turn_taking.py --mode furhat --end-speech-timeout 2.0
```

| Timeout | user hears silence | Did the robot cut you off? |
|---|---|---|
| 0.5 s | | |
| 1.0 s | | |
| 2.0 s | | |

- With the fake, how does "user hears silence" change with the timeout?
- **On the SDK or robot:** answer with a hesitation, such as "I'd like... um... some roses". At which timeout does the robot cut you off mid-sentence?
- What's the best setting for a quick yes/no question, and for an open question? Could the robot change it during the conversation?

### Experiment 6: Your best robot

Combine the settings into the most natural-feeling robot you can. Report your settings, your median "user hears silence" (or "robot starts talking" in demo mode), and one thing that still feels unnatural.

---

## Analysing turns.csv

Each row is one answer with its settings and timings (in seconds). A quick summary with pandas (`pip install pandas`):

```python
import pandas as pd
df = pd.read_csv("turns.csv")
print(df.groupby(["model", "stream", "filler"])[["first_sentence", "full_answer", "first_speech"]].median())
```

Delete `turns.csv` to start fresh.

## Example results

From test runs on a MacBook with `llama3` (8B), in demo mode and with the fake Furhat. Your numbers will differ:

| Question | Setting | first sentence | full answer | robot starts talking |
|---|---|---|---|---|
| long | stream | 0.4 s | 4.6 s | 0.4 s |
| short | stream | 0.8–1.0 s | 0.8–1.0 s | 0.8–1.0 s |
| short | stream + filler | 0.9 s | 0.9 s | 0.0 s (answer at 1.4 s) |

The long answer is the whole point of streaming: the robot started talking more than 4 seconds sooner.

---

## How the code works

| File | What it does |
|---|---|
| `turn_taking.py` | The lab app. `generate()` streams Ollama's answer and splits it into sentences; `run_demo()` and `run_furhat()` speak them and handle interruptions; `Turn` records the timings. |
| `fake_furhat.py` | A fake Realtime API server with a scripted user, for testing without a robot |
| `flower_shop.txt` | What the robot knows |

In Furhat mode the app starts one long listen with these settings, then reacts to events:

```jsonc
{"type": "request.listen.start", "concat": true,
 "stop_no_speech": false, "stop_user_end": false,
 "stop_robot_start": false,      // true when barge-in is off
 "resume_robot_end": true,
 "end_speech_timeout": 1.0}
```

Each sentence is sent as its own `request.speak.text` with `"abort": false`, so Furhat speaks them one after another. A `request_id` such as `t2-answer-5` ties each spoken sentence to its turn, so the timings only count that turn's speech.

## Going further

- Speak while the user is still talking: use `"partial": true` and `response.hear.partial` to prepare an answer early.
- Add **backchannels**: a small nod (`request.gesture.start`) while the user speaks.
- Port the best settings to the Kotlin skill in [`../furhat-ollama-skill`](../furhat-ollama-skill).
