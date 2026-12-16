package es.resale.empire.sync

internal object Push : TokenProvider {
    override val available = false

    override suspend fun current(): String = error("Firebase sin configurar")

    override suspend fun remove() {}
}
