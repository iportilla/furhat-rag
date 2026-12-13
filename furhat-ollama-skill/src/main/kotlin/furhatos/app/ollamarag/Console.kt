package furhatos.app.ollamarag

import furhatos.app.ollamarag.rag.Brain
import furhatos.app.ollamarag.rag.Config

/**
 * Test the brain without FurhatOS: type questions in the terminal.
 * Run: java -cp build/libs/OllamaRag.skill furhatos.app.ollamarag.ConsoleKt
 */
fun main() {
    println("Embedding ${Config.docs} with ${Config.embedModel} at ${Config.ollamaUrl}...")
    Brain.load()
    println("Indexed ${Brain.chunkCount} chunks. Ask a question (bye to quit).\n")
    while (true) {
        print("You: ")
        val q = readLine()?.trim() ?: break
        if (q.isEmpty()) continue
        if (q.lowercase().trimEnd('.', '!', '?') in setOf("bye", "goodbye", "quit", "exit")) break
        println("Robot: ${Brain.answer(q)}\n")
    }
    println("Robot: Goodbye!")
}
