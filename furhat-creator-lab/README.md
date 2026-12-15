# Lab: A research guide in Furhat Creator

Build a character that answers questions about social and humanoid robots from 43 articles, **without code**. You'll give it knowledge, test what it says against the sources, and find out where this approach stops working.

**You'll learn:**

- how Creator uses the text you give it, and how much it can use;
- which file formats work;
- how to write a prompt for a robot that speaks;
- how to spot answers the sources don't support.

**Time:** about 60 minutes · **Code:** none (one optional Python script)

| File | What it is |
|---|---|
| [character-description.txt](character-description.txt) | Who the robot is and how it should speak |
| [creator-knowledge.txt](creator-knowledge.txt) | Key facts from the 43 articles, about 5,000 characters |
| [sources.md](sources.md) | The articles, numbered as in the knowledge file |
| [ask.py](ask.py) | Optional: try the character on your computer with Ollama |

## How Creator uses your knowledge

```mermaid
flowchart LR
    D["Character<br/>Description"] --> P
    K["Knowledge text<br/>pasted or linked"] --> P
    H["Conversation<br/>so far"] --> P
    P["One prompt<br/>10,000 characters max<br/>(Creator 1.2.2)"] --> L["LLM"] --> F["Furhat speaks"]
```

Creator doesn't search your documents. It puts the text into the prompt every time. The voice RAG app in this repo works differently: it searches for the few passages that match each question.

| | Creator | RAG ([app.py](../app.py), [furhat-ollama](../furhat-ollama)) |
|---|---|---|
| What the model sees | All the knowledge, every time | The best-matching passages |
| How much you can give it | A few pages | Many documents |
| Code | None | Python |
| Good for | A focused character with key facts | Detailed questions about long documents |

The 43 articles are about 2.4 million characters, so the full text would never fit. That's why this lab uses a digest.

## Which file format?

Creator can also load knowledge from a public link, under **Integration → External sources**. These are the results of running each format through the document reader in **Creator 1.2.2 (April 2025)**. A newer Creator may behave differently.

| Link to a… | Result |
|---|---|
| `.txt` file | Works, line breaks kept |
| `.md` file served as text | Works, but line breaks are lost |
| `.md` file served as a download | Fails |
| `.pdf`, `.doc` or `.docx` file | Fails: unsupported type |

Plain text is the safe choice. Pasting it into the description is simpler still, because nothing has to be online.

## Part 1: Build the character (15 min)

You need Creator on a Furhat robot or in the SDK. Furhat's docs say that talking to a character for **more than 30 seconds needs a premium license**, and that the SDK needs a license that includes Creator. No access? Use [ask.py](#no-robot-use-askpy) for Parts 1 to 3.

1. Open Creator and select **+** next to **My Characters**.
2. Give it a name, a face, a language and a voice.
3. Paste all of `character-description.txt` into **Character Description**.
4. Paste all of `creator-knowledge.txt` below it.
5. **Save**, then **Run**.

## Part 2: Run the demo (15 min)

The wording changes every time. Check that the key point is right.

| # | Ask | Listen for | Article |
|---|---|---|---|
| 1 | What can you tell me about? | Health care, autism, education, shops, home, space | All |
| 2 | Do companion robots really reduce loneliness? | A 95% result for ElliQ **and** a caution about the evidence | 30, 31, 32 |
| 3 | Will robots replace teachers? | No: they assist, and teach narrow topics well | 8 |
| 4 | Can robots help children with autism? | Skills improved at home with a robot | 6, 11 |
| 5 | Is there a downside to that? | Engagement with a robot may not carry over to people | 10 |
| 6 | Have robots been used as companions in space? | CIMON on the space station | 39, 40, 41 |
| 7 | What's the weather tomorrow? | It should say it doesn't know | None |

Question 2 is the best one for an audience: a good answer gives the headline and the caution.

### More questions

- **Health:** What makes people accept robots in health care? What roles can robots play in elder care?
- **Education:** Do robot tutors help university students? Why use a physical robot instead of a voice assistant?
- **Shops:** Can a robot sell more bread? Should a robot look human?
- **Market and home:** How big will the humanoid robot market be? Can I buy a robot for my home?
- **Space:** How could robots help on a trip to Mars?

### Follow-ups

Ask these straight after an answer, without repeating the topic: *Who did that study? Is there any evidence against it? Can you say that more simply?*

### Avoid in a live demo

- Methods or statistics: the robot has only a line or two per article.
- Requests to quote or read an article: the full text isn't loaded.
- Today's news or prices.

## Part 3: Catch the robot out (20 min)

Language models fill gaps with things that sound right. Find some.

1. Ask ten questions and write down each answer.
2. Compare each claim with `creator-knowledge.txt`, then with the article in [sources.md](sources.md).
3. Mark it **supported**, **not supported** or **wrong**.

| Question | Claim | Verdict | Article |
|---|---|---|---|
| | | | |

**What we found** testing with a small local model (Gemma 3), not Creator:

| Problem | Example | What we did |
|---|---|---|
| Stage directions | "(Tilts head slightly, blinking)", which the robot would read aloud | Told it to say only spoken words |
| Invented methods | Asked how a study was done, it made up "surveys and interviews" | Told it to admit when it doesn't know |
| Mixed-up dates | It gave ElliQ's 2023 result the date of a 2026 article | Put the year in that line of the knowledge |
| Missed facts | It couldn't answer "Can a robot sell more bread?" | Used the words people ask with |
| Still happens | It said ElliQ is on sale now, which the knowledge doesn't say | Nothing yet. Can you fix it? |

## Part 4: Improve it (10 min)

Change **one thing at a time**, then ask the same questions again.

- Change the audience: make the robot talk to eight-year-olds, or to hospital managers.
- Remove the line that starts "If asked how a study was done", and ask "How do they know that?"
- Add your own article in the same one- or two-line style, with a new number. Can the robot use it?
- Fix the ElliQ problem from Part 3.

## Discuss

- The robot sounds equally sure when it is right and when it is wrong. What should a robot do to show doubt?
- The digest was written with AI help from abstracts and key passages. How would you check it?
- When would you move from Creator to RAG?

## No robot? Use ask.py

It needs Python 3 and [Ollama](https://ollama.com), and no other packages.

```bash
ollama pull gemma3
```

```bash
python3 ask.py
```

Use `python3 ask.py --test` to ask the main demo questions in one go. Answers will differ from Creator's, which uses a different model.

## If something goes wrong

| Problem | Try |
|---|---|
| The robot doesn't know facts from the end of the knowledge file | The prompt may be over the limit, and extra linked text is cut from the end. Shorten it. |
| "The provided link is invalid" | Use a public link that ends in `.txt` and needs no login |
| The conversation stops after about 30 seconds | Check the license |
| Answers are too long | Lower the word limit in the description |

## Next

- [Furhat with a local LLM](../furhat-ollama): the same idea with your own code and a real document search
- [Turn-taking lab](../furhat-turn-taking): make the conversation feel natural
- [Intro to Kotlin skills and the Realtime API](../guides/intro-kotlin-skills-and-realtime-api.md)

**Notes:** Creator details come from [Furhat's documentation](https://docs.furhat.io/furhat-ai-creator/creator) and from testing Creator 1.2.2 on Dec 15, 2026. This character hasn't been run in Creator or on a robot yet. Only the digest is here, because some of the articles are paywalled or copyrighted; read them at the links in [sources.md](sources.md).
