package com.folio.launcher.data

/**
 * Everyday words for well-known apps, so "browser" finds Chrome and "bank" finds Monzo. Kept by
 * hand and short: single lowercase words, and only ones the app's own name doesn't have. [Ranking]
 * reads this once per app list, not on every keystroke.
 */
internal object AppWords {
    /** The everyday words for [packageName], with its maker's name ("google maps" is labelled just "Maps"). */
    fun words(packageName: String): List<String> = table[packageName].orEmpty() + maker(packageName)

    private fun maker(packageName: String): List<String> = when {
        packageName.startsWith("com.google.android.") -> listOf("google")
        packageName.startsWith("com.samsung.android.") || packageName.startsWith("com.sec.android.") -> listOf("samsung")
        packageName.startsWith("com.microsoft.") -> listOf("microsoft")
        else -> emptyList()
    }

    private val table: Map<String, List<String>> by lazy {
        val out = HashMap<String, List<String>>()
        fun add(words: String, vararg packages: String) {
            for (p in packages) out[p] = (out[p].orEmpty() + words.split(' ')).distinct()
        }
        add(
            "browser web internet",
            "com.android.chrome", "com.brave.browser", "org.mozilla.firefox", "com.microsoft.emmx",
            "com.duckduckgo.mobile.android", "com.sec.android.app.sbrowser", "com.opera.browser", "com.vivaldi.browser",
        )
        add("google", "com.android.chrome", "com.android.vending")
        add("search", "com.google.android.googlequicksearchbox")
        add(
            "email mail inbox",
            "com.google.android.gm", "com.microsoft.office.outlook", "com.samsung.android.email.provider",
            "ch.protonmail.android", "com.yahoo.mobile.client.android.mail", "com.fsck.k9", "net.thunderbird.android",
        )
        add("camera photo selfie", "com.sec.android.app.camera", "com.google.android.GoogleCamera")
        add("photos pictures gallery", "com.google.android.apps.photos", "com.sec.android.gallery3d")
        add(
            "maps navigation directions satnav",
            "com.google.android.apps.maps", "com.waze", "com.citymapper.app.release",
        )
        add(
            "bank banking money",
            "co.uk.getmondo", "com.starlingbank.android", "com.revolut.revolut", "com.chase.intl",
            "com.barclays.android.barclaysmobilebanking", "com.grppl.android.shell.CMBlloydsTSB73",
            "com.grppl.android.shell.halifax", "com.grppl.android.shell.BOS", "com.rbs.mobile.android.natwest",
            "com.rbs.mobile.android.rbs", "uk.co.santander.santanderUK", "co.uk.Nationwide.Mobile",
            "uk.co.hsbc.hsbcukmobilebanking", "uk.co.tsb.newmobilebank", "com.firstdirect.bankingonthego",
        )
        add("money pay", "com.paypal.android.p2pmobile", "com.transferwise.android")
        add("pay cards tickets", "com.google.android.apps.walletnfcrel", "com.samsung.android.spay")
        add(
            "music songs",
            "com.spotify.music", "com.google.android.apps.youtube.music", "com.apple.android.music", "com.amazon.mp3",
            "deezer.android.app", "com.aspiro.tidal", "com.soundcloud.android",
        )
        add("podcasts", "com.spotify.music", "au.com.shiftyjelly.pocketcasts", "com.bbc.sounds")
        add("radio", "com.bbc.sounds")
        add("books audiobooks", "com.audible.application")
        add("books reading", "com.amazon.kindle")
        add(
            "messages texts sms",
            "com.google.android.apps.messaging", "com.samsung.android.messaging",
        )
        add(
            "messages chat",
            "com.whatsapp", "com.whatsapp.w4b", "org.telegram.messenger", "org.thoughtcrime.securesms",
            "com.facebook.orca", "com.discord",
        )
        add("chat work", "com.Slack", "com.microsoft.teams", "com.mattermost.rn")
        add("meeting video call", "us.zoom.videomeetings", "com.google.android.apps.tachyon", "com.microsoft.teams")
        add("phone call dialler dialer", "com.google.android.dialer", "com.samsung.android.dialer")
        add("contacts people", "com.google.android.contacts", "com.samsung.android.app.contacts")
        add("taxi cab ride", "com.ubercab", "ee.mtakso.client", "taxi.android.client", "me.lyft.android")
        add("food takeaway delivery", "com.ubercab.eats", "com.deliveroo.orderapp", "com.justeat.app.uk")
        add("groceries supermarket", "com.tesco.grocery.view", "com.sainsburys.gol")
        add("trains tickets railway", "com.thetrainline", "uk.co.nationalrail.google")
        add("trains tube bus underground", "uk.gov.tfl.tflgo", "com.citymapper.app.release")
        add("hotels travel holiday", "com.booking", "com.airbnb.android")
        add("flights travel holiday", "net.skyscanner.android.main", "com.ryanair.cheapflights", "com.mttnow.droid.easyjet")
        add("video videos tube", "com.google.android.youtube")
        add(
            "tv films movies",
            "com.netflix.mediaclient", "com.amazon.avod.thirdpartyclient", "com.disney.disneyplus",
            "bbc.iplayer.android", "air.ITVMobilePlayer", "com.channel4.ondemand", "com.plexapp.android",
        )
        add("flix", "com.netflix.mediaclient")
        add("video player", "org.videolan.vlc")
        add("shopping shop", "com.amazon.mShop.android.shopping", "com.ebay.mobile", "fr.vinted", "com.etsy.android")
        add(
            "social",
            "com.facebook.katana", "com.instagram.android", "com.twitter.android", "com.zhiliaoapp.musically",
            "com.snapchat.android", "com.reddit.frontpage", "com.linkedin.android", "com.instagram.barcelona",
        )
        add("twitter tweets", "com.twitter.android")
        add("jobs work", "com.linkedin.android")
        add("news headlines", "bbc.mobile.news.uk", "com.guardian", "com.google.android.apps.magazines")
        add(
            "notes notepad",
            "com.google.android.keep", "com.samsung.android.app.notes", "com.microsoft.office.onenote", "notion.id",
            "md.obsidian",
        )
        add(
            "todo tasks reminders list",
            "com.google.android.apps.tasks", "com.todoist", "com.microsoft.todos", "com.ticktick.task",
            "com.samsung.android.app.reminder",
        )
        add("calendar diary schedule", "com.google.android.calendar", "com.samsung.android.calendar")
        add("alarm timer stopwatch", "com.google.android.deskclock", "com.sec.android.app.clockpackage")
        add("sums maths", "com.google.android.calculator", "com.sec.android.app.popupcalculator")
        add("downloads documents", "com.google.android.apps.nbu.files", "com.sec.android.app.myfiles")
        add("files cloud storage", "com.google.android.apps.docs", "com.dropbox.android", "com.microsoft.skydrive")
        add("documents writing", "com.google.android.apps.docs.editors.docs", "com.microsoft.office.word")
        add("spreadsheet", "com.google.android.apps.docs.editors.sheets", "com.microsoft.office.excel")
        add("presentation", "com.google.android.apps.docs.editors.slides", "com.microsoft.office.powerpoint")
        add("wifi bluetooth preferences", "com.android.settings")
        add("apps store", "com.android.vending", "com.sec.android.app.samsungapps")
        add("weather forecast", "com.sec.android.daemonapp", "uk.gov.metoffice.weather.android", "bbc.mobile.weather")
        add("health steps", "com.sec.android.app.shealth", "com.google.android.apps.fitness", "com.fitbit.FitbitMobile")
        add("running cycling fitness", "com.strava", "com.garmin.android.apps.connectmobile")
        add("doctor health prescriptions", "com.nhs.online.nhsonline")
        add("codes 2fa", "com.google.android.apps.authenticator2", "com.azure.authenticator")
        add("passwords", "com.x8bit.bitwarden", "com.onepassword.android")
        add("language", "com.google.android.apps.translate")
        add("lights smart", "com.google.android.apps.chromecast.app", "com.samsung.android.oneconnect", "com.philips.lighting.hue2")
        add("recorder memo", "com.sec.android.app.voicenote", "com.google.android.apps.recorder")
        add("ai assistant", *AiKind.entries.flatMap { it.packages }.toTypedArray())
        out
    }
}
