"""
A fake Furhat for the turn-taking lab: a tiny Realtime API server on ws://localhost:9000/v1/events.

It plays a scripted user and prints every event, so you can run turn_taking.py --mode furhat
without a robot or the SDK. Speech takes as long as real speech would (about 2.8 words a second),
and Furhat's end-of-speech timeout is added before each hear.end, like on the real robot.

Run:   python fake_furhat.py
       python fake_furhat.py "idle:Do you deliver?" "interrupt:Wait, how much?" "idle:goodbye"

Each scripted line is  when:text  where `when` is
  idle       the user speaks after the robot has been quiet for a second
  interrupt  the user cuts in 1.5 seconds after the robot starts talking
It is a simulation for testing code: timings for speech recognition are not real.
"""

import asyncio
import json
import sys
import time

import websockets

WORDS_PER_SECOND = 2.8
DEFAULT_SCRIPT = [
    "idle:When are you open on weekends?",
    "interrupt:Sorry, actually, how much is delivery?",
    "idle:goodbye",
]
T0 = time.monotonic()


def log(direction, event):
    shown = {k: v for k, v in event.items() if k != "type"}
    print(f"{time.monotonic() - T0:7.2f}s {direction} {event['type']} {json.dumps(shown) if shown else ''}", flush=True)


class FakeFurhat:
    def __init__(self, ws, script):
        self.ws, self.script = ws, script
        self.queue: asyncio.Queue = asyncio.Queue()
        self.stop_current = asyncio.Event()
        self.speaking_since = None      # time the current utterance started, or None
        self.quiet_since = time.monotonic()
        self.listen = None              # listen settings from request.listen.start
        self.robot_replied = False      # has the robot spoken since the user's last turn?

    async def send(self, event):
        log("→", event)
        await self.ws.send(json.dumps(event))

    async def speaker(self):
        """Robot speech: one queued utterance at a time."""
        while True:
            event = await self.queue.get()
            self.stop_current.clear()
            self.speaking_since = time.monotonic()
            self.robot_replied = True
            await self.send({"type": "response.speak.start", "request_id": event.get("request_id")})
            duration = len(event["text"].split()) / WORDS_PER_SECOND
            try:
                await asyncio.wait_for(self.stop_current.wait(), duration)
                aborted = True
            except asyncio.TimeoutError:
                aborted = False
            self.speaking_since = None
            self.quiet_since = time.monotonic()
            await self.send({"type": "response.speak.end", "aborted": aborted,
                             "request_id": event.get("request_id")})

    def robot_busy(self):
        return self.speaking_since is not None or not self.queue.empty()

    async def user(self):
        """The scripted user."""
        for line in self.script:
            when, text = line.split(":", 1)
            while True:
                if when == "interrupt":
                    while not (self.speaking_since and time.monotonic() - self.speaking_since > 1.5):
                        await asyncio.sleep(0.05)
                else:
                    while (not self.robot_replied or self.robot_busy()
                           or time.monotonic() - self.quiet_since < 1.0):
                        await asyncio.sleep(0.05)
                # Real Furhat doesn't hear you while it talks if stop_robot_start is true
                if self.robot_busy() and self.listen.get("stop_robot_start", True):
                    print(f"        (user says {text!r} while the robot talks, but Furhat isn't "
                          "listening: stop_robot_start=true. The user will repeat it.)", flush=True)
                    await asyncio.sleep(len(text.split()) / WORDS_PER_SECOND)
                    when = "idle"
                    continue
                break
            print(f"        (user starts saying {text!r})", flush=True)
            await self.send({"type": "response.hear.start"})
            await asyncio.sleep(len(text.split()) / WORDS_PER_SECOND)            # user talking
            await asyncio.sleep(float(self.listen.get("end_speech_timeout", 1.0)))  # silence before Furhat decides
            self.robot_replied = False
            await self.send({"type": "response.hear.end", "text": text})

    async def run(self):
        tasks = [asyncio.create_task(self.speaker())]
        try:
            async for raw in self.ws:
                event = json.loads(raw)
                log("←", event)
                kind = event.get("type")
                if kind == "request.auth":
                    await self.send({"type": "response.auth", "access": True})
                elif kind == "request.speak.text":
                    if event.get("abort"):
                        self.clear_speech()
                    await self.queue.put(event)
                elif kind == "request.speak.stop":
                    self.clear_speech()
                elif kind == "request.listen.start" and self.listen is None:
                    self.listen = event
                    tasks.append(asyncio.create_task(self.user()))
        finally:
            for t in tasks:
                t.cancel()

    def clear_speech(self):
        while not self.queue.empty():
            self.queue.get_nowait()
        self.stop_current.set()


async def main():
    script = sys.argv[1:] or DEFAULT_SCRIPT
    print("Fake Furhat on ws://localhost:9000/v1/events  (Ctrl+C to stop)")
    print("Script: " + " | ".join(script) + "\n")
    async with websockets.serve(lambda ws: FakeFurhat(ws, script).run(), "localhost", 9000):
        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
