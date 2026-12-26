import javax.inject.Inject

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

val bloodVersion = "0.0.23"
val nextNdk = "30.0.16248370"

// Its own switch, not "is there a keystore": release.yml has the keystore too, and its `assembleRelease` must not build this.
val nextRelease = providers.gradleProperty("next.release").orNull == "true"

fun signingValue(name: String): String =
    providers.environmentVariable(name).orNull?.takeIf { it.isNotBlank() }
        ?: throw GradleException("-Pnext.release=true signs the APK, so $name must be set.")

/** Builds one Blood package into an arm64 library for the APK. */
abstract class BloodLibrary @Inject constructor(private val exec: ExecOperations) : DefaultTask() {
    @get:InputFiles
    @get:PathSensitive(PathSensitivity.RELATIVE)
    abstract val sources: ConfigurableFileCollection

    @get:Internal
    abstract val packageDir: DirectoryProperty

    @get:Input
    abstract val entry: Property<String>

    @get:Input
    abstract val libraryName: Property<String>

    @get:Input
    abstract val version: Property<String>

    @get:Internal
    abstract val compiler: Property<String>

    @get:Input
    abstract val ndkVersion: Property<String>

    @get:Internal
    abstract val ndk: Property<String>

    @get:OutputDirectory
    abstract val output: DirectoryProperty

    @TaskAction
    fun build() {
        check(File(compiler.get()).canExecute()) {
            "Blood ${version.get()} is not at ${compiler.get()}. Unpack its release there, or set BLOOD_BIN."
        }
        check(File(ndk.get()).isDirectory) {
            "Android NDK ${ndkVersion.get()} is not at ${ndk.get()}. Install it with: sdkmanager \"ndk;${ndkVersion.get()}\""
        }
        val library = output.file("arm64-v8a/${libraryName.get()}").get().asFile
        library.parentFile.mkdirs()
        // Gets the packages package.lock pins; does nothing once they are here.
        blood("pkg", "fetch")
        blood("build", entry.get(), "--emit", "cdylib", "--target", "android-arm64", "-o", library.path)
    }

    private fun blood(vararg args: String) {
        exec.exec {
            workingDir(packageDir)
            // The compiler is chosen by path: never let a pin or this machine's default swap it.
            environment("BLOOD_TOOLCHAIN", "local")
            environment("ANDROID_NDK_HOME", ndk.get())
            // Blood finds the NDK's own C compiler; one set for this machine would be used instead of it.
            environment.remove("BLOOD_CC")
            commandLine(compiler.get(), *args)
        }
    }
}

android {
    // Opagent's own: its sources and resources are compiled here too, and they name R and BuildConfig by this package.
    namespace = "com.folio.launcher"
    compileSdk = 37
    ndkVersion = nextNdk

    defaultConfig {
        applicationId = "com.folio.launcher.next"
        minSdk = 31
        targetSdk = 35
        versionCode = 6
        versionName = "0.5.0"
        ndk { abiFilters += "arm64-v8a" }
        // Opagent keeps the hub, the phone tools, the alarms and the updates. This app never starts them.
        buildConfigField("boolean", "TRIAL", "true")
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

    packaging {
        resources {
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

    val sdk = sdkComponents.sdkDirectory
    fun library(task: String, path: String, from: String, name: String) = tasks.register<BloodLibrary>(task) {
        val dir = rootProject.layout.projectDirectory.dir(path)
        packageDir.set(dir)
        sources.from(dir.asFileTree.matching { exclude("**/*.md", "build/**", "tools/**") })
        entry.set(from)
        libraryName.set(name)
        version.set(bloodVersion)
        compiler.set(
            providers.environmentVariable("BLOOD_BIN")
                .orElse(providers.systemProperty("user.home").map { "$it/.local/opt/blood-$bloodVersion/blood" }),
        )
        ndkVersion.set(nextNdk)
        ndk.set(sdk.map { it.dir("ndk/$nextNdk").asFile.path })
    }
    val scene = library("bloodScene", "blood/scene", "scene.tick", "libopagent_scene.so")
    val home = library("bloodLibrary", "blood/app", "next.load", "libnext.so")
    home.configure {
        // scene_jni.c reads the scene's header.
        sources.from(rootProject.layout.projectDirectory.file("blood/scene/host/scene.h"))
        // The packages it names, and the workspace that lets it.
        sources.from(rootProject.layout.projectDirectory.file("blood/workspace.blood"))
        sources.from(rootProject.layout.projectDirectory.file("blood/package.lock"))
        for (beside in listOf("blood/core", "blood/kit")) {
            sources.from(rootProject.layout.projectDirectory.dir(beside).asFileTree.matching { include("**/*.blood") })
        }
        // One at a time: both fetch packages into the same place.
        mustRunAfter(scene)
    }
    onVariants {
        it.sources.jniLibs?.addGeneratedSourceDirectory(home, BloodLibrary::output)
        it.sources.jniLibs?.addGeneratedSourceDirectory(scene, BloodLibrary::output)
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
