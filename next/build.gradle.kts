plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

// Its own switch, not "is there a keystore": release.yml has the keystore too, and its `assembleRelease` must not build this.
val nextRelease = providers.gradleProperty("next.release").orNull == "true"

fun signingValue(name: String): String =
    providers.environmentVariable(name).orNull?.takeIf { it.isNotBlank() }
        ?: throw GradleException("-Pnext.release=true signs the APK, so $name must be set.")

android {
    // Opagent's own: its sources and resources are compiled here too, and they name R and BuildConfig by this package.
    namespace = "com.folio.launcher"
    compileSdk = 37
    ndkVersion = BLOOD_NDK

    defaultConfig {
        applicationId = "com.folio.launcher.next"
        minSdk = 31
        targetSdk = 35
        versionCode = 7
        versionName = "0.6.0"
        ndk { abiFilters += "arm64-v8a" }
        // Opagent keeps the hub, the phone tools, the alarms and the updates. This app never starts them.
        buildConfigField("boolean", "TRIAL", "true")
        // The shared sources' texts stay Opagent's here.
        buildConfigField("String", "APP_NAME", "\"Opagent\"")
        buildConfigField("String", "DIAGNOSTICS_URL", "\"\"")
    }

    sourceSets.getByName("main") {
        val app = rootProject.layout.projectDirectory.dir("app/src/main")
        java.directories += app.dir("java").asFile.path
        kotlin.directories += app.dir("java").asFile.path
        res.directories += app.dir("res").asFile.path
        assets.directories += app.dir("assets").asFile.path
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    lint {
        // Opagent's sources ask for permissions that only its own manifest has. :app:lintDebug checks them against that one.
        disable += listOf("MissingPermission", "NotificationPermission")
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

    if (nextRelease) {
        val releaseKey = signingConfigs.create("release") {
            storeFile = file(signingValue("FOLIO_STORE_FILE"))
            storePassword = signingValue("FOLIO_STORE_PASSWORD")
            keyAlias = signingValue("FOLIO_KEY_ALIAS")
            keyPassword = signingValue("FOLIO_KEY_PASSWORD")
        }
        buildTypes.getByName("release") {
            signingConfig = releaseKey
            isMinifyEnabled = true
            isShrinkResources = true
            // Opagent's own rules, the ones for what the libraries find by name among them.
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                rootProject.file("app/proguard-rules.pro"),
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

androidComponents {
    // Without the switch there is no release variant, so a plain `assembleRelease` neither needs Blood nor builds this.
    beforeVariants(selector().withBuildType("release")) { it.enable = nextRelease }

    val libraries = bloodLibraries(sdkComponents.sdkDirectory)
    val themes = themeList()
    onVariants {
        for (library in libraries) it.sources.jniLibs?.addGeneratedSourceDirectory(library, BloodLibrary::output)
        it.sources.kotlin?.addGeneratedSourceDirectory(themes, ThemeList::output)
    }
}

// The same list as app/build.gradle.kts: its sources are compiled here.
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
