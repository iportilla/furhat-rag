package furhatos.app.ollamarag.flow

import furhatos.app.ollamarag.rag.Brain
import furhatos.app.ollamarag.rag.Config
import furhatos.flow.kotlin.*
import furhatos.gestures.Gestures
import furhatos.nlu.common.Goodbye

/** Engagement parameters (same as the SDK template) */
const val MAX_NUMBER_OF_USERS = 2
const val DISTANCE_TO_ENGAGE = 1.0

/** Load the documents, then wait for a user (or start at once on the virtual Furhat). */
val Init: State = state {
    init {
        users.setSimpleEngagementPolicy(DISTANCE_TO_ENGAGE, MAX_NUMBER_OF_USERS)
    }
    onEntry {
        // Blocking work (HTTP to Ollama) goes inside call { } so the flow stays responsive
        val error = call {
            try { Brain.load(); null } catch (e: Exception) { e.message ?: e.toString() }
        } as String?
        if (error != null) {
            println("Could not load documents: $error")
            furhat.say("I can't reach my Ollama brain at ${Config.ollamaUrl}. Please check it is running.")
            terminate()
        }
        println("Indexed ${Brain.chunkCount} chunks with ${Config.embedModel}; answering with ${Config.chatModel}")
        when {
            furhat.isVirtual() -> goto(Chat)
            users.hasAny() -> { furhat.attend(users.random); goto(Chat) }
            else -> goto(Idle)
        }
    }
}

/** Template behaviour: look at people who come and go. */
val Parent: State = state {
    onUserEnter(instant = true) {
        when {
            furhat.isAttendingUser -> furhat.glance(it)
            else -> furhat.attend(it)
        }
    }
    onUserLeave(instant = true) {
        when {
            !users.hasAny() -> { furhat.attendNobody(); goto(Idle) }
            furhat.isAttending(it) -> furhat.attend(users.other)
            else -> furhat.glance(it.head.location)
        }
    }
}

val Idle: State = state {
    onEntry {
        furhat.attendNobody()
    }
    onUserEnter {
        furhat.attend(it)
        goto(Chat)
    }
}

/** The conversation: every utterance goes to Ollama, the answer is spoken. */
val Chat: State = state(Parent) {
    onEntry {
        Brain.forget()
        furhat.ask("Hi! Ask me anything about my documents.")
    }

    onResponse<Goodbye> {
        furhat.say("Goodbye!")
        goto(Idle)
    }

    onResponse {
        val question = it.text
        furhat.gesture(Gestures.Thoughtful)
        val reply = call {
            try { Brain.answer(question) } catch (e: Exception) {
                println("Ollama error: ${e.message}")
                "Sorry, I couldn't reach my brain just now."
            }
        } as String
        furhat.ask(reply)
    }

    onNoResponse {
        furhat.listen()
    }
}
