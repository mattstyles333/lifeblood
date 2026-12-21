package com.folio.launcher.phone.actions

import android.Manifest
import android.content.Context
import android.net.Uri
import android.provider.ContactsContract

internal data class ContactEntry(
    val name: String,
    val numbers: List<String>,
    val emails: List<String>,
)

internal data class ResolvedRecipient(val name: String?, val number: String)

internal sealed interface RecipientResolution {
    data class Ok(val recipient: ResolvedRecipient) : RecipientResolution
    data class Err(val code: String) : RecipientResolution
}

/**
 * Contacts lookups for hub actions and phone events. Reads only on the caller's thread (actions
 * use Dispatchers.IO); returns names and numbers to the hub result, never logs them.
 */
internal object PhoneContacts {
    private val numeric = Regex("^[0-9+()\\-\\s.]+$")

    fun find(context: Context, query: String, limit: Int): List<ContactEntry> {
        if (!granted(context)) return emptyList()
        val entries = ArrayList<ContactEntry>()
        val uri = ContactsContract.Contacts.CONTENT_FILTER_URI.buildUpon()
            .appendPath(Uri.encode(query))
            .build()
        val projection = arrayOf(ContactsContract.Contacts._ID, ContactsContract.Contacts.DISPLAY_NAME)
        runCatching {
            context.contentResolver.query(uri, projection, null, null, null)?.use { cursor ->
                val idIdx = cursor.getColumnIndexOrThrow(ContactsContract.Contacts._ID)
                val nameIdx = cursor.getColumnIndexOrThrow(ContactsContract.Contacts.DISPLAY_NAME)
                while (entries.size < limit && cursor.moveToNext()) {
                    val id = cursor.getLong(idIdx)
                    val name = cursor.getString(nameIdx)?.trim().orEmpty()
                    if (name.isEmpty()) continue
                    entries += ContactEntry(name, numbersFor(context, id), emailsFor(context, id))
                }
            }
        }
        return entries
    }

    fun nameForNumber(context: Context, number: String): String? {
        if (!granted(context) || number.isBlank()) return null
        val uri = Uri.withAppendedPath(
            ContactsContract.PhoneLookup.CONTENT_FILTER_URI,
            Uri.encode(number),
        )
        return runCatching {
            context.contentResolver.query(
                uri,
                arrayOf(ContactsContract.PhoneLookup.DISPLAY_NAME),
                null,
                null,
                null,
            )?.use { cursor ->
                if (cursor.moveToFirst()) cursor.getString(0)?.trim()?.takeIf { it.isNotEmpty() } else null
            }
        }.getOrNull()
    }

    /** Resolves a phone number or contact name to one number; a name must match exactly one number. */
    fun resolve(context: Context, to: String): RecipientResolution {
        val raw = to.trim()
        if (raw.isEmpty()) return RecipientResolution.Err("bad_args")
        if (looksLikeNumber(raw)) {
            val name = nameForNumber(context, raw)
            return RecipientResolution.Ok(ResolvedRecipient(name, raw))
        }
        if (!granted(context)) return RecipientResolution.Err("bad_args:not_found")
        val matches = contactsByName(context, raw)
        if (matches.isEmpty()) return RecipientResolution.Err("bad_args:not_found")
        if (matches.size > 1) return RecipientResolution.Err("bad_args:ambiguous")
        val match = matches.single()
        val numbers = match.second
        if (numbers.isEmpty()) return RecipientResolution.Err("bad_args:not_found")
        if (numbers.size > 1) return RecipientResolution.Err("bad_args:ambiguous")
        return RecipientResolution.Ok(ResolvedRecipient(match.first, numbers.single()))
    }

    private fun looksLikeNumber(value: String): Boolean =
        value.count { it.isDigit() } >= 3 && numeric.matches(value)

    private fun granted(context: Context): Boolean =
        Needs.granted(context, Manifest.permission.READ_CONTACTS)

    /** (display name, distinct numbers) for each matching contact. */
    private fun contactsByName(context: Context, name: String): List<Pair<String, List<String>>> {
        val exact = queryContacts(
            context,
            ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
            "display_name = ? COLLATE NOCASE",
            arrayOf(name),
        )
        if (exact.isNotEmpty()) return exact
        val filter = ContactsContract.CommonDataKinds.Phone.CONTENT_FILTER_URI.buildUpon()
            .appendPath(Uri.encode(name))
            .build()
        return queryContacts(context, filter, null, null)
    }

    private fun queryContacts(
        context: Context,
        uri: Uri,
        selection: String?,
        args: Array<String>?,
    ): List<Pair<String, List<String>>> {
        val grouped = LinkedHashMap<Long, Pair<String, MutableList<String>>>()
        val projection = arrayOf(
            ContactsContract.CommonDataKinds.Phone.CONTACT_ID,
            ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME,
            ContactsContract.CommonDataKinds.Phone.NUMBER,
        )
        runCatching {
            context.contentResolver.query(uri, projection, selection, args, null)?.use { cursor ->
                val idIdx = cursor.getColumnIndexOrThrow(ContactsContract.CommonDataKinds.Phone.CONTACT_ID)
                val nameIdx = cursor.getColumnIndexOrThrow(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME)
                val numberIdx = cursor.getColumnIndexOrThrow(ContactsContract.CommonDataKinds.Phone.NUMBER)
                while (cursor.moveToNext()) {
                    val id = cursor.getLong(idIdx)
                    val display = cursor.getString(nameIdx)?.trim().orEmpty()
                    val number = cursor.getString(numberIdx)?.trim().orEmpty()
                    if (display.isEmpty()) continue
                    val current = grouped[id]
                    if (current == null) {
                        val list = ArrayList<String>()
                        if (number.isNotEmpty()) list += number
                        grouped[id] = display to list
                    } else if (number.isNotEmpty() && number !in current.second) {
                        current.second += number
                    }
                }
            }
        }
        return grouped.values.map { it.first to it.second.toList() }
    }

    private fun numbersFor(context: Context, contactId: Long): List<String> {
        val out = ArrayList<String>()
        runCatching {
            context.contentResolver.query(
                ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
                arrayOf(ContactsContract.CommonDataKinds.Phone.NUMBER),
                "contact_id = ?",
                arrayOf(contactId.toString()),
                null,
            )?.use { cursor ->
                while (cursor.moveToNext()) {
                    val number = cursor.getString(0)?.trim().orEmpty()
                    if (number.isNotEmpty() && number !in out) out += number
                }
            }
        }
        return out
    }

    private fun emailsFor(context: Context, contactId: Long): List<String> {
        val out = ArrayList<String>()
        runCatching {
            context.contentResolver.query(
                ContactsContract.CommonDataKinds.Email.CONTENT_URI,
                arrayOf(ContactsContract.CommonDataKinds.Email.ADDRESS),
                "contact_id = ?",
                arrayOf(contactId.toString()),
                null,
            )?.use { cursor ->
                while (cursor.moveToNext()) {
                    val email = cursor.getString(0)?.trim().orEmpty()
                    if (email.isNotEmpty() && email !in out) out += email
                }
            }
        }
        return out
    }
}
