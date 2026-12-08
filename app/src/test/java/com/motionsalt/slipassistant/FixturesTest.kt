package com.motionsalt.slipassistant

import com.motionsalt.slipassistant.core.*
import com.networknt.schema.JsonSchemaFactory
import com.networknt.schema.SpecVersion
import com.fasterxml.jackson.databind.ObjectMapper
import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test

/** Kotlin side of the A2 acceptance check: the shared fixtures validate against the shared schemas and parse in our client. */
class FixturesTest {
    private fun res(path: String) = javaClass.classLoader!!.getResourceAsStream(path)!!.readBytes().toString(Charsets.UTF_8)
    private val mapper = ObjectMapper()
    private val factory = JsonSchemaFactory.getInstance(SpecVersion.VersionFlag.V202012) { b -> b.schemaMappers { m -> m.mapPrefix("https://slip-assistant/schemas/", "classpath:schemas/") } }

    @Test fun everyFixtureBehavesAsDeclared() {
        val manifest = Json.parseToJsonElement(res("fixtures/manifest.json")).jsonArray
        assertTrue(manifest.size >= 40)
        for (item in manifest) {
            val o = item.jsonObject; val file = o["file"]!!.jsonPrimitive.content; val schemaName = o["schema"]!!.jsonPrimitive.content; val valid = o["valid"]!!.jsonPrimitive.boolean
            val schema = factory.getSchema(java.net.URI("https://slip-assistant/schemas/$schemaName"))
            val errors = schema.validate(mapper.readTree(res("fixtures/$file")))
            assertEquals("$file: ${errors.firstOrNull()?.message}", valid, errors.isEmpty())
        }
    }

    @Test fun clientParsesEveryValidServerEventAndBlock() {
        val manifest = Json.parseToJsonElement(res("fixtures/manifest.json")).jsonArray
        var events = 0; var blocks = 0
        for (item in manifest) {
            val o = item.jsonObject; val file = o["file"]!!.jsonPrimitive.content
            if (!o["valid"]!!.jsonPrimitive.boolean) continue
            val text = res("fixtures/$file")
            if (file.startsWith("valid/event_")) { assertNotNull(file, parseEvent(text)); events++ }
            if (file.startsWith("valid/block_")) { val b = parseBlock(Json.parseToJsonElement(text).jsonObject); blocks++; if (!file.contains("unknown")) assertFalse(file, b is Block.Unknown) else assertTrue(b is Block.Unknown) }
        }
        assertTrue(events >= 12 && blocks >= 9)
    }

    @Test fun invalidBlocksDegradeToFallbackNotCrash() {
        for (f in listOf("block_text_no_markdown", "block_choices_empty")) assertTrue(parseBlock(Json.parseToJsonElement(res("fixtures/invalid/$f.json")).jsonObject) is Block.Unknown)
        assertTrue(parseBlock(buildJsonObject { put("type", "slip_card") }) is Block.Unknown)
    }

    @Test fun outgoingMessagesValidateAgainstSchema() {
        val schema = factory.getSchema(java.net.URI("https://slip-assistant/schemas/app-to-backend.schema.json"))
        val slip = Json.parseToJsonElement(res("fixtures/valid/slip.json")).jsonObject
        val msgs = listOf(chatSend("m1", "hi", listOf(HistoryTurn("user", "a"), HistoryTurn("assistant", "b")), slip), chatSend("m2", "x", emptyList(), null, "choice"),
            toolResultOk("r1", slip), toolResultError("r2", "blocked", "no"), pingMessage(), chatNewMessage(), chatCancelMessage("m1"), disconnectMessage())
        for (m in msgs) assertTrue(m, schema.validate(mapper.readTree(m)).isEmpty())
    }
}
