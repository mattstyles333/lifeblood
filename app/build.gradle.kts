import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

val releaseSigningProps = Properties().apply {
    val file = rootProject.file("keystore.properties")
    if (file.isFile) {
        file.inputStream().use { load(it) }
    }
    fun fromEnv(key: String, env: String) {
        val value = System.getenv(env)
        if (!value.isNullOrBlank()) {
            setProperty(key, value)
        }
    }
    fromEnv("storeFile", "FOLIO_STORE_FILE")
    fromEnv("storePassword", "FOLIO_STORE_PASSWORD")
    fromEnv("keyAlias", "FOLIO_KEY_ALIAS")
    fromEnv("keyPassword", "FOLIO_KEY_PASSWORD")
    if (getProperty("keyAlias").isNullOrBlank()) {
        setProperty("keyAlias", "lifeblood")
    }
}

val releaseStoreFile: File? = releaseSigningProps.getProperty("storeFile")?.let { path ->
    val file = File(path)
    if (file.isAbsolute) file else rootProject.file(path)
}

// Default diagnostics endpoint for release builds: the FOLIO_DIAGNOSTICS_URL env var (a release
// CI repo variable) or Gradle property folio.diagnosticsUrl. Empty = Folio sends nothing.
val diagnosticsUrl: String =
    (System.getenv("FOLIO_DIAGNOSTICS_URL") ?: providers.gradleProperty("folio.diagnosticsUrl").orNull).orEmpty().trim()

val canSignRelease: Boolean =
    releaseStoreFile?.isFile == true &&
        !releaseSigningProps.getProperty("storePassword").isNullOrBlank() &&
        !releaseSigningProps.getProperty("keyPassword").isNullOrBlank()

android {
    namespace = "com.folio.launcher"
    compileSdk = 37
    ndkVersion = BLOOD_NDK

    defaultConfig {
        applicationId = "com.lifeblood.launcher"
        minSdk = 31
        targetSdk = 35
        versionCode = 210
        versionName = "3.5.0"
        ndk { abiFilters += "arm64-v8a" }
        // True only in next/, which compiles these sources beside its own and must not act on the hub or the phone.
        buildConfigField("boolean", "TRIAL", "false")
        // The name the owner reads. next/ compiles the same sources and keeps its own.
        buildConfigField("String", "APP_NAME", "\"Lifeblood\"")
        // The hand-over's provider is Opagent's alone: two installed apps can't declare one authority.
        val giver = applicationId == "com.folio.launcher"
        manifestPlaceholders["handoverAuthority"] =
            if (giver) "com.folio.launcher.handover" else "$applicationId.handover_off"
        manifestPlaceholders["handoverOn"] = giver.toString()
    }

    signingConfigs {
        if (canSignRelease) {
            create("release") {
                storeFile = releaseStoreFile
                storePassword = releaseSigningProps.getProperty("storePassword")
                keyAlias = releaseSigningProps.getProperty("keyAlias")
                keyPassword = releaseSigningProps.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        release {
            // Never commit a URL here: release CI fills it from a repo variable; local builds get "".
            buildConfigField("String", "DIAGNOSTICS_URL", "\"${diagnosticsUrl.replace("\"", "")}\"")
            isMinifyEnabled = true
            isShrinkResources = true
            if (canSignRelease) {
                signingConfig = signingConfigs.getByName("release")
            }
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
        }
        debug {
            // Debug builds never send (even when CI has the variable).
            buildConfigField("String", "DIAGNOSTICS_URL", "\"\"")
            isMinifyEnabled = false
        }
    }

    // The Blood home: its shell, Blood's own Java view and its fonts. They stay in next/ for now, which compiles
    // app/src/main beside them, so each module lists the other's folders and neither depends on the other.
    sourceSets.getByName("main") {
        val next = rootProject.layout.projectDirectory.dir("next/src/main")
        java.directories += next.dir("java").asFile.path
        kotlin.directories += next.dir("kotlin").asFile.path
        res.directories += next.dir("res").asFile.path
        assets.directories += next.dir("assets").asFile.path
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    // The app's words are English only; the libraries' other languages are dead weight.
    androidResources { localeFilters += "en" }

    packaging {
        resources {
            // Read only by kotlin-reflect and the coroutines debugger, neither of which is here.
            excludes += setOf("**/*.kotlin_builtins", "DebugProbesKt.bin")
            excludes += "/META-INF/{AL2.0,LGPL2.1}"
        }
    }
}

androidComponents {
    val libraries = bloodLibraries(sdkComponents.sdkDirectory)
    val themes = themeList()
    onVariants {
        for (library in libraries) it.sources.jniLibs?.addGeneratedSourceDirectory(library, BloodLibrary::output)
        it.sources.kotlin?.addGeneratedSourceDirectory(themes, ThemeList::output)
    }
}

dependencies {
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.graphics)
    implementation(libs.androidx.compose.foundation)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.compose.animation)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.navigation.compose)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.datastore.preferences)
    implementation(libs.androidx.palette.ktx)
    implementation(libs.okhttp)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.kotlinx.coroutines.play.services)
    implementation(libs.play.services.location)
    implementation(libs.androidx.profileinstaller)
    implementation(libs.androidx.health.connect)
    implementation(libs.androidx.work.runtime.ktx)
    // Push wake only: FCM with runtime options from the hub (no google-services.json or plugin).
    implementation(platform(libs.firebase.bom))
    implementation(libs.firebase.messaging)
    // Optional Shizuku module (contract v2.3): shell and privileged toggles via UserService.
    implementation(libs.shizuku.api)
    implementation(libs.shizuku.provider)
}

afterEvaluate {
    tasks.named("assembleRelease").configure {
        doFirst {
            check(canSignRelease) {
                "Release builds must be signed. Copy keystore.properties.example to keystore.properties, or set FOLIO_STORE_FILE, FOLIO_STORE_PASSWORD, and FOLIO_KEY_PASSWORD."
            }
        }
    }
}
