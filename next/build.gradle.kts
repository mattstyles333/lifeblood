import javax.inject.Inject

plugins {
    alias(libs.plugins.android.application)
}

val bloodVersion = "0.0.23"
val nextNdk = "30.0.16248370"

// Its own switch, not "is there a keystore": release.yml has the keystore too, and its `assembleRelease` must not build this.
val nextRelease = providers.gradleProperty("next.release").orNull == "true"

fun signingValue(name: String): String =
    providers.environmentVariable(name).orNull?.takeIf { it.isNotBlank() }
        ?: throw GradleException("-Pnext.release=true signs the APK, so $name must be set.")

/** Builds `blood/app` into the arm64 library the shell loads. */
abstract class BloodLibrary @Inject constructor(private val exec: ExecOperations) : DefaultTask() {
    @get:InputFiles
    @get:PathSensitive(PathSensitivity.RELATIVE)
    abstract val sources: ConfigurableFileCollection

    @get:Internal
    abstract val packageDir: DirectoryProperty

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
        val library = output.file("arm64-v8a/libnext.so").get().asFile
        library.parentFile.mkdirs()
        // Gets the packages package.lock pins; does nothing once they are here.
        blood("pkg", "fetch")
        blood("build", "next.load", "--emit", "cdylib", "--target", "android-arm64", "-o", library.path)
    }

    private fun blood(vararg args: String) {
        exec.exec {
            workingDir(packageDir)
            // The compiler is chosen by path: never let a pin or this machine's default swap it.
            environment("BLOOD_TOOLCHAIN", "local")
            environment("ANDROID_NDK_HOME", ndk.get())
            commandLine(compiler.get(), *args)
        }
    }
}

android {
    namespace = "com.folio.launcher.next"
    compileSdk = 37
    ndkVersion = nextNdk

    defaultConfig {
        applicationId = "com.folio.launcher.next"
        minSdk = 31
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0"
        ndk { abiFilters += "arm64-v8a" }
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
            // The library calls BloodView by name through JNI, so R8 stays off.
            isMinifyEnabled = false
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
    val library = tasks.register<BloodLibrary>("bloodLibrary") {
        val dir = rootProject.layout.projectDirectory.dir("blood/app")
        packageDir.set(dir)
        sources.from(dir.asFileTree.matching { exclude("**/*.md") })
        version.set(bloodVersion)
        compiler.set(
            providers.environmentVariable("BLOOD_BIN")
                .orElse(providers.systemProperty("user.home").map { "$it/.local/opt/blood-$bloodVersion/blood" }),
        )
        ndkVersion.set(nextNdk)
        ndk.set(sdk.map { it.dir("ndk/$nextNdk").asFile.path })
    }
    onVariants { it.sources.jniLibs?.addGeneratedSourceDirectory(library, BloodLibrary::output) }
}
