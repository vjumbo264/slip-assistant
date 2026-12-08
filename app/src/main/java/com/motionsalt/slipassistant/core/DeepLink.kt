package com.motionsalt.slipassistant.core

import java.net.URI
import java.net.URLDecoder

data class ConnectTarget(val baseUrl: String, val token: String)
sealed interface LinkResult {
    data class Ok(val target: ConnectTarget) : LinkResult
    data class Bad(val reason: String) : LinkResult
}

private val TOKEN_RE = Regex("^[A-Za-z0-9_-]{16,128}$")
private val HOST_RE = Regex("^[a-z0-9-]+(\\.[a-z0-9-]+)*\\.trycloudflare\\.com$")

/** Accepts slipassistant://connect?u=<https tunnel>&t=<token>, also when pasted inside other text. */
fun parseConnectLink(raw: String?): LinkResult {
    val text = raw?.trim().orEmpty()
    if (text.isEmpty()) return LinkResult.Bad("Nothing to open.")
    val m = Regex("slipassistant://connect\\?[^\\s\"'<>]+").find(text)
        ?: return LinkResult.Bad("This is not a Slip Assistant link.")
    val query = m.value.substringAfter('?').substringBefore('#')
    val params = query.split('&').mapNotNull { p ->
        val i = p.indexOf('='); if (i < 1) null else p.substring(0, i) to try { URLDecoder.decode(p.substring(i + 1), "UTF-8") } catch (e: Exception) { "" }
    }.toMap()
    val u = params["u"] ?: return LinkResult.Bad("The link has no address.")
    val t = params["t"] ?: return LinkResult.Bad("The link has no key.")
    if (!TOKEN_RE.matches(t)) return LinkResult.Bad("The link key looks wrong.")
    val uri = try { URI(u) } catch (e: Exception) { return LinkResult.Bad("The link address looks wrong.") }
    if (uri.scheme != "https") return LinkResult.Bad("The link address must be secure.")
    val host = uri.host?.lowercase() ?: return LinkResult.Bad("The link address looks wrong.")
    if (!HOST_RE.matches(host) || uri.port != -1 && uri.port != 443) return LinkResult.Bad("The link points to an address this app does not trust.")
    return LinkResult.Ok(ConnectTarget("https://$host", t))
}
