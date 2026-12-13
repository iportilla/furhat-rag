package furhatos.app.ollamarag.rag

import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.Properties
import kotlin.math.sqrt

/** Settings from ollama.properties, overridable with environment variables. */
object Config {
    private val props = Properties().apply {
        Config::class.java.getResourceAsStream("/ollama.properties")?.use { load(it) }
    }

    private fun get(key: String, default: String): String =
        System.getenv(key.uppercase().replace('.', '_'))
            ?: props.getProperty(key)?.trim()
            ?: default

    val ollamaUrl = get("ollama.url", "http://localhost:11434").trimEnd('/')
    val chatModel = get("chat.model", "llama3.2")
    val embedModel = get("embed.model", "nomic-embed-text")
    val docs = get("docs", "flower_shop.txt").split(",").map { it.trim() }.filter { it.isNotEmpty() }
}

/** Minimal Ollama client: /api/embed and /api/chat, no streaming. */
object Ollama {
    private fun post(path: String, body: JSONObject): JSONObject {
        val conn = URL("${Config.ollamaUrl}$path").openConnection() as HttpURLConnection
        conn.requestMethod = "POST"
        conn.doOutput = true
        conn.connectTimeout = 5_000
        conn.readTimeout = 120_000
        conn.setRequestProperty("Content-Type", "application/json")
        conn.outputStream.use { it.write(body.toString().toByteArray()) }
        if (conn.responseCode != 200) {
            val err = conn.errorStream?.bufferedReader()?.readText() ?: ""
            throw IllegalStateException("Ollama ${conn.responseCode} on $path: $err")
        }
        return JSONObject(conn.inputStream.bufferedReader().readText())
    }

    fun embed(texts: List<String>): List<DoubleArray> =
        texts.chunked(32).flatMap { batch ->
            val arr = post("/api/embed", JSONObject()
                .put("model", Config.embedModel)
                .put("input", JSONArray(batch))
            ).getJSONArray("embeddings")
            (0 until arr.length()).map { i ->
                val v = arr.getJSONArray(i)
                normalise(DoubleArray(v.length()) { v.getDouble(it) })
            }
        }

    fun chat(messages: List<Pair<String, String>>): String {
        val msgs = JSONArray()
        messages.forEach { (role, content) -> msgs.put(JSONObject().put("role", role).put("content", content)) }
        return post("/api/chat", JSONObject()
            .put("model", Config.chatModel)
            .put("messages", msgs)
            .put("stream", false)
        ).getJSONObject("message").getString("content").trim()
    }

    private fun normalise(v: DoubleArray): DoubleArray {
        val n = sqrt(v.sumOf { it * it })
        return if (n == 0.0) v else DoubleArray(v.size) { v[it] / n }
    }
}

data class Chunk(val doc: String, val text: String)

/** Retrieval-augmented answers from the documents bundled in resources/docs. */
object Brain {
    private var chunks: List<Chunk> = emptyList()
    private var vectors: List<DoubleArray> = emptyList()
    private val history = mutableListOf<Pair<String, String>>()

    val chunkCount get() = chunks.size

    /** Reads and embeds the documents. Call once at start; throws if Ollama is unreachable. */
    fun load() {
        chunks = Config.docs.flatMap { name ->
            val text = Brain::class.java.getResourceAsStream("/docs/$name")
                ?.bufferedReader()?.readText()
                ?: throw IllegalStateException("Document not found in resources/docs: $name")
            splitChunks(text).map { Chunk(name, it) }
        }
        vectors = Ollama.embed(chunks.map { it.text })
    }

    fun answer(question: String, k: Int = 4): String {
        val q = Ollama.embed(listOf(question)).first()
        val best = vectors.indices
            .sortedByDescending { i -> vectors[i].indices.sumOf { vectors[i][it] * q[it] } }
            .take(k)
            .map { chunks[it] }
        val context = best.mapIndexed { i, c -> "[${i + 1}] (${c.doc}) ${c.text}" }.joinToString("\n\n")
        val system = "You are a friendly social robot. Your answers are spoken aloud, so keep them " +
            "short (2-4 sentences) and conversational, no markdown or lists. " +
            "Answer using ONLY the context below. If the answer isn't in the context, say you don't know.\n\n" +
            "Context:\n$context"
        val reply = Ollama.chat(listOf("system" to system) + history.takeLast(6) + listOf("user" to question))
        history += "user" to question
        history += "assistant" to reply
        return reply
    }

    fun forget() = history.clear()

    private fun splitChunks(text: String, size: Int = 300, overlap: Int = 50): List<String> {
        val words = text.split(Regex("\\s+")).filter { it.isNotEmpty() }
        return (words.indices step (size - overlap)).map { words.subList(it, minOf(it + size, words.size)).joinToString(" ") }
    }
}
