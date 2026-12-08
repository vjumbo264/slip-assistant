package com.motionsalt.slipassistant.data

import android.content.Context
import androidx.room.*

@Entity(tableName = "messages")
data class MessageEntity(@PrimaryKey val id: String, val seq: Long, val role: String, val text: String, val blocksJson: String)

@Dao
interface MessageDao {
    @Query("SELECT * FROM messages ORDER BY seq ASC") suspend fun all(): List<MessageEntity>
    @Upsert suspend fun upsert(items: List<MessageEntity>)
    @Query("DELETE FROM messages") suspend fun clear()
}

@Database(entities = [MessageEntity::class], version = 1, exportSchema = false)
abstract class AppDb : RoomDatabase() {
    abstract fun dao(): MessageDao
    companion object {
        fun create(ctx: Context): AppDb = Room.databaseBuilder(ctx.applicationContext, AppDb::class.java, "chat.db").fallbackToDestructiveMigration().build()
    }
}
