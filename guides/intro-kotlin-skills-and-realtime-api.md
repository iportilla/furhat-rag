# Intro: programming Furhat with Kotlin skills and the Realtime API

This guide is for people who know Python and have used **Furhat Creator**, and now want to write their own code for Furhat. It explains the two ways to do that, **Kotlin skills** and the **Realtime API**, and how they relate to the examples in this repo:

- [`furhat-ollama/`](../furhat-ollama): Python + Realtime API
- [`furhat-ollama-skill/`](../furhat-ollama-skill): Kotlin skill

Both answer questions from your documents with a local LLM on [Ollama](https://ollama.com); they differ only in how they talk to Furhat.

---

## 1. Three ways to program Furhat

```mermaid
flowchart TB
    subgraph FOS["FurhatOS: on the robot, or the SDK on your computer"]
        direction LR
        Core["Speech recognition · voice · face<br/>gaze · gestures · user tracking"]
        Creator["Creator skill<br/>(no code, cloud LLM)"] --> Core
        Kotlin["Kotlin skill<br/>(your code runs inside)"] --> Core
        RT["Realtime API<br/>WebSocket :9000"] --> Core
    end
    Py["Your program<br/>(Python or any language)"] -->|"JSON events"| RT
```

| | Creator | Kotlin skill | Realtime API |
|---|---|---|---|
| What you write | Prompts and settings in a web UI | A Kotlin program, built into a `.skill` file | A program in any language that sends JSON over a WebSocket |
| Where your logic runs | Furhat's skill + cloud LLM | **Inside** FurhatOS (on the robot or the SDK) | **Outside**, on any computer that can reach port 9000 |
| How the conversation is modelled | Built in | States and triggers (a state machine) | Your own loop reacting to events |
| LLM | Furhat's cloud choice | Anything your code calls (e.g. Ollama) | Anything your code calls (e.g. Ollama) |
| Deploy to a robot | Built in | Upload the `.skill` file | Keep your program running and connected |
| Good for | Quick demos with no code | Polished, self-contained robot apps | Python users, prototypes, linking Furhat to other systems |

The Realtime API may involve licensing costs; check with Furhat for your robot or SDK. Kotlin skills don't use the Realtime API.

---

## 2. Kotlin skills

### What a skill is

A **skill** is a Kotlin (JVM) program packaged as a `.skill` file. FurhatOS starts it, and the skill tells Furhat what to do through the `furhatos` library (`furhat-commons`). Creator skills are skills too; you're writing one by hand.

```text
my-skill/
├── build.gradle          # build: Kotlin + furhat-commons + shadow plugin
├── skill.properties      # name, main class, language, requirements
└── src/main/kotlin/furhatos/app/myskill/
    ├── main.kt           # class MySkill : Skill() — starts the flow
    └── flow/             # the states of the conversation
```

The Furhat SDK can generate this skeleton for you. `./gradlew shadowJar` builds `build/libs/<Name>.skill`.

### States and triggers

A skill's conversation is a **state machine**. Each `state` reacts to **triggers**: something happened (the user spoke, a user walked in, a timer fired), so run this code.

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Greeting: onUserEnter
    Greeting --> Greeting: onResponse (any answer)
    Greeting --> Idle: onResponse<Goodbye>, or onUserLeave
```

| Trigger | Fires when |
|---|---|
| `onEntry { }` | The flow enters the state |
| `onExit { }` | The flow leaves the state |
| `onResponse { }` | The user said something (catch-all; `it.text` is what they said) |
| `onResponse<Yes> { }` | The user's words matched an **intent** (here, the built-in `Yes`) |
| `onNoResponse { }` | Furhat listened and heard nothing |
| `onUserEnter { }` / `onUserLeave { }` | A person walks up to, or away from, the robot |
| `onTime(…) { }` | A timer fires |

And the actions you call inside them:

| Action | What it does |
|---|---|
| `furhat.say("…")` | Speak, and wait until done |
| `furhat.ask("…")` | Speak, then listen; the answer arrives as `onResponse` / `onNoResponse` |
| `furhat.listen()` | Listen without speaking |
| `furhat.gesture(Gestures.Smile)` | Play a gesture (`Nod`, `Thoughtful`, `BigSmile`, …) |
| `furhat.attend(user)` / `furhat.glance(user)` | Look at someone, steadily or briefly |
| `goto(OtherState)` | Move to another state |
| `call { … }` | Run blocking code (e.g. an HTTP request) without freezing the robot, and return its result |
| `terminate()` | Leave the current state flow |

### A complete small example

```kotlin
val Idle: State = state {
    onEntry { furhat.attendNobody() }
    onUserEnter {
        furhat.attend(it)
        goto(Greeting)
    }
}

val Greeting: State = state {
    onEntry {
        furhat.ask("Hi there! Would you like to hear our opening hours?")
    }
    onResponse<Yes> {
        furhat.gesture(Gestures.Smile)
        furhat.say("We're open 9 to 6 on weekdays and 10 to 4 on weekends.")
        goto(Idle)
    }
    onResponse<No> {
        furhat.say("Okay, have a nice day!")
        goto(Idle)
    }
    onNoResponse {
        furhat.ask("Sorry, I didn't catch that. Opening hours?")
    }
}
```

### Intents: understanding what was said

An **intent** is a meaning with example phrases. Furhat matches what the user says to the closest intent, so `onResponse<Order>` fires for "I'd like to order" and "can I buy some flowers".

```kotlin
class Order : Intent() {
    override fun getExamples(lang: Language) =
        listOf("I want to order", "can I buy some flowers", "I'd like a bouquet")
}
```

`furhatos.nlu.common` already has `Yes`, `No`, `Goodbye`, `Greeting` and more. With an LLM, you often need just one catch-all `onResponse { }` and let the model handle meaning, as `furhat-ollama-skill` does.

### Calling an LLM from a skill

Network calls are blocking, so wrap them in `call { }`:

```kotlin
onResponse {
    val question = it.text
    furhat.gesture(Gestures.Thoughtful)
    val reply = call { Brain.answer(question) } as String   // HTTP to Ollama
    furhat.ask(reply)
}
```

### Running a skill

```mermaid
flowchart LR
    Code["Kotlin code"] -->|"./gradlew shadowJar"| File["Name.skill"]
    File -->|"run main / java -jar"| SDK["SDK on your computer<br/>virtual Furhat"]
    File -->|"upload in web interface"| Robot["Furhat robot"]
```

- **In development:** start the SDK, then run the skill's `main` from IntelliJ IDEA (or `java -jar` the `.skill`). It connects to the SDK on the same machine, and the virtual Furhat acts it out.
- **On the robot:** upload the `.skill` file in the robot's web interface. The skill then runs **on the robot**, so any server it calls (such as Ollama) must be reachable from the robot, not just from your laptop.
- Only one skill should run at a time. Stop Creator skills before starting yours.

---

## 3. The Realtime API

### What it is

The Realtime API is a **WebSocket** server inside FurhatOS, at `ws://<FURHAT_IP>:9000/v1/events`. Your program connects to it and exchanges **JSON events**:

- `request.*`: you ask Furhat to do something (speak, listen, gesture, look).
- `response.*`: Furhat tells you what happened (finished speaking, heard text, user appeared).
- An optional `request_id` lets you match a response to your request.

There's also an interactive **playground** at `http://<FURHAT_IP>:9000/`, useful for trying events by hand.

### One conversation turn

```mermaid
sequenceDiagram
    participant App as Your program
    participant F as Furhat (Realtime API)
    App->>F: connect ws://FURHAT_IP:9000/v1/events
    opt authentication enabled
        App->>F: request.auth {key}
        F-->>App: response.auth {access: true}
    end
    App->>F: request.speak.text {text: "Hi! How can I help?"}
    F-->>App: response.speak.start
    F-->>App: response.speak.end
    App->>F: request.listen.start
    F-->>App: response.hear.start
    F-->>App: response.hear.end {text: "When are you open?"}
    Note over App: call your LLM
    App->>F: request.speak.text {text: answer}
```

The raw messages are plain JSON:

```text
→ {"type": "request.speak.text", "text": "Which room are you looking for?"}
← {"type": "response.speak.end", ...}
→ {"type": "request.listen.start", "stop_user_end": true}
← {"type": "response.hear.end", "text": "the library", ...}
```

### Common events

| You want to… | Send | You'll receive |
|---|---|---|
| Authenticate | `request.auth` | `response.auth` |
| Speak | `request.speak.text` | `response.speak.start`, `response.speak.end` |
| Stop speaking | `request.speak.stop` | |
| Listen | `request.listen.start` | `response.hear.start`, `response.hear.end` (with `text`) |
| Stop listening | `request.listen.stop` | |
| Gesture | `request.gesture.start` | |
| Look at someone | `request.attend.user` | |
| Know who's there | `request.users.*` | `response.users.data` |
| Change voice | `request.voice.config` | |

FurhatOS 3.0 rejects fields it doesn't know, so send only documented fields.

### Using it from Python

Furhat's Python client wraps these events: `pip install furhat-realtime-api`. A synchronous example, adapted from Furhat's `hello_world.py`:

```python
from furhat_realtime_api import FurhatClient

furhat = FurhatClient("localhost")        # add auth_key="..." if required
furhat.connect()
furhat.request_speak_text("Hello, I am Furhat.")
furhat.disconnect()
```

For real conversations, the async client is event-driven, adapted from Furhat's `ollama_async.py`:

```python
import asyncio
from furhat_realtime_api import AsyncFurhatClient, Events

furhat = AsyncFurhatClient("localhost")        # add auth_key="..." if required

async def on_hear_end(event):
    reply = await ask_llm(event["text"])       # your LLM call
    await furhat.request_speak_text(reply)

async def main():
    await furhat.connect()
    furhat.add_handler(Events.response_hear_end, on_hear_end)
    await furhat.request_speak_text("Hi! How can I help?")
    # Keep listening: pause while the robot talks, resume when it's done
    await furhat.request_listen_start(
        concat=True, stop_no_speech=False, stop_user_end=False,
        stop_robot_start=True, resume_robot_end=True, end_speech_timeout=0.5,
    )
    await asyncio.Event().wait()               # run until Ctrl+C

asyncio.run(main())
```

`furhat-ollama/furhat_ollama.py` in this repo skips the client and sends the raw JSON itself with the `websockets` library, so you can see exactly what goes over the wire.

### Access and security

By default the Realtime API accepts **only programs on the same machine** as FurhatOS. In the web interface you can widen that:

| Scope | Default | Recommended when needed |
|---|---|---|
| Same machine (localhost) | Always allowed | — |
| Same local network | Disabled | Enabled **with authentication** |
| Anywhere | Disabled | Enabled with authentication only |

Anyone who can reach port 9000 without a key can make the robot speak and stream its camera and microphone, so always use authentication beyond localhost.

---

## 4. The same action, both ways

| Action | Kotlin skill | Realtime API (JSON) | Python client |
|---|---|---|---|
| Speak | `furhat.say("Hi")` | `request.speak.text` | `request_speak_text("Hi")` |
| Speak then listen | `furhat.ask("Hi?")` | `request.speak.text`, then `request.listen.start` | the same two calls |
| Get what the user said | `onResponse { it.text }` | `response.hear.end` → `text` | handler for `Events.response_hear_end` |
| Nothing heard | `onNoResponse { }` | `response.hear.end` with empty `text` | check `event["text"]` |
| Gesture | `furhat.gesture(Gestures.Nod)` | `request.gesture.start` | |
| Look at the user | `furhat.attend(user)` | `request.attend.user` | `request_attend_user()` |
| Someone walks up | `onUserEnter { }` | `request.users.*` → `response.users.data` | `request_users_once()` |
| Call an LLM | `call { … }` inside a trigger | in your own program | in your own program |

---

## 5. Which one should I use?

```mermaid
flowchart TD
    Q1{"Do you need custom code<br/>or a local LLM?"} -->|No| C["Creator"]
    Q1 -->|Yes| Q2{"Must it run on the robot<br/>with nothing else switched on?"}
    Q2 -->|Yes| K["Kotlin skill<br/>furhat-ollama-skill/"]
    Q2 -->|No| Q3{"Is your team Python-first,<br/>or linking other systems?"}
    Q3 -->|Yes| R["Realtime API<br/>furhat-ollama/"]
    Q3 -->|No| K
```

A practical path for a class or a project:

1. **Prototype in Python** with `furhat-ollama` demo mode (no robot, no Realtime API).
2. **Try it with a face:** `furhat-ollama --mode furhat` on the SDK, or `furhat-ollama-skill` on the SDK.
3. **Ship it:** the Kotlin skill on the robot for a standalone demo, or the Python app if a computer will stay connected.

---

## Next: the turn-taking lab

[`furhat-turn-taking/`](../furhat-turn-taking) puts the Realtime API to work: measure how long the robot takes to answer, stream answers sentence by sentence, add fillers, let users interrupt (barge-in), and tune the end-of-speech timeout. It includes a fake Furhat, so it runs without a robot.

## Further reading

- Furhat Realtime API docs: <https://docs.furhat.io/realtime-api/intro>
- Furhat skill docs: <https://docs.furhat.io/skills/>
- Furhat example code on GitHub: <https://github.com/FurhatRobotics/>
