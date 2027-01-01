import java.io.ByteArrayOutputStream
import java.io.File
import javax.inject.Inject
import org.gradle.api.DefaultTask
import org.gradle.api.GradleException
import org.gradle.api.Project
import org.gradle.api.file.ConfigurableFileCollection
import org.gradle.api.file.Directory
import org.gradle.api.file.DirectoryProperty
import org.gradle.api.provider.Property
import org.gradle.api.provider.Provider
import org.gradle.api.services.BuildService
import org.gradle.api.services.BuildServiceParameters
import org.gradle.api.tasks.Input
import org.gradle.api.tasks.InputFiles
import org.gradle.api.tasks.Internal
import org.gradle.api.tasks.OutputDirectory
import org.gradle.api.tasks.PathSensitive
import org.gradle.api.tasks.PathSensitivity
import org.gradle.api.tasks.TaskAction
import org.gradle.api.tasks.TaskProvider
import org.gradle.process.ExecOperations

/** The Blood compiler and Android NDK both apps' libraries are built with. CI installs the same two. */
const val BLOOD_VERSION = "0.0.30"
const val BLOOD_NDK = "30.0.16248370"

/** Where `blood toolchain install` puts the pinned compiler, else a release unpacked by hand. */
private fun defaultBlood(home: String): String {
    val installed = "$home/.blood/toolchains/v$BLOOD_VERSION/blood"
    return if (File(installed).canExecute()) installed else "$home/.local/opt/blood-$BLOOD_VERSION/blood"
}

/** One Blood build at a time, across both modules: they fetch packages into the same place. */
abstract class BloodLock : BuildService<BuildServiceParameters.None>

/** Builds one Blood package into an arm64 library for an APK. */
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

    @get:Internal
    abstract val compiler: Property<String>

    @get:Internal
    abstract val ndk: Property<String>

    /** So that another pin builds again. */
    @get:Input
    val pins: String = "Blood $BLOOD_VERSION, NDK $BLOOD_NDK"

    @get:OutputDirectory
    abstract val output: DirectoryProperty

    @TaskAction
    fun build() {
        val library = output.file("arm64-v8a/${libraryName.get()}").get().asFile
        // Whatever goes wrong below, an earlier build's library must not stay.
        library.delete()
        if (!File(compiler.get()).canExecute()) {
            throw GradleException(
                "${libraryName.get()} needs Blood $BLOOD_VERSION, which is not at ${compiler.get()}. " +
                    "Unpack its release there, or set BLOOD_BIN. No APK is built without its libraries.",
            )
        }
        if (!File(ndk.get()).isDirectory) {
            throw GradleException(
                "${libraryName.get()} needs Android NDK $BLOOD_NDK, which is not at ${ndk.get()}. " +
                    "Install it with: sdkmanager \"ndk;$BLOOD_NDK\"",
            )
        }
        val said = ByteArrayOutputStream()
        blood("--version", to = said)
        if (!Regex("(^|[^0-9.])${Regex.escape(BLOOD_VERSION)}($|[^0-9.])").containsMatchIn(said.toString().trim())) {
            throw GradleException("${compiler.get()} is not Blood $BLOOD_VERSION: it says \"${said.toString().trim()}\".")
        }
        library.parentFile.mkdirs()
        // Gets the packages package.lock pins; does nothing once they are here.
        blood("pkg", "fetch")
        blood("build", entry.get(), "--emit", "cdylib", "--target", "android-arm64", "-o", library.path)
        if (!library.isFile) throw GradleException("Blood built no ${libraryName.get()}.")
    }

    private fun blood(vararg args: String, to: ByteArrayOutputStream? = null) {
        exec.exec {
            workingDir(packageDir)
            // The compiler is chosen by path: never let a pin or this machine's default swap it.
            environment("BLOOD_TOOLCHAIN", "local")
            environment("ANDROID_NDK_HOME", ndk.get())
            // Blood finds the NDK's own C compiler; one set for this machine would be used instead of it.
            environment.remove("BLOOD_CC")
            if (to != null) standardOutput = to
            commandLine(compiler.get(), *args)
        }
    }
}

/**
 * Registers the two libraries of the Blood home, `libnext.so` and `libopagent_scene.so`. Each module that carries
 * the home adds both outputs to its jniLibs.
 */
fun Project.bloodLibraries(sdk: Provider<Directory>): List<TaskProvider<BloodLibrary>> {
    val root = rootProject.layout.projectDirectory
    val lock = gradle.sharedServices.registerIfAbsent("blood", BloodLock::class.java) { maxParallelUsages.set(1) }
    fun library(task: String, path: String, from: String, name: String) =
        tasks.register(task, BloodLibrary::class.java) {
            val dir = root.dir(path)
            usesService(lock)
            packageDir.set(dir)
            sources.from(dir.asFileTree.matching { exclude("**/*.md", "build/**", "tools/**") })
            entry.set(from)
            libraryName.set(name)
            compiler.set(
                providers.environmentVariable("BLOOD_BIN")
                    .orElse(providers.systemProperty("user.home").map { defaultBlood(it) }),
            )
            ndk.set(sdk.map { it.dir("ndk/$BLOOD_NDK").asFile.path })
        }
    val scene = library("bloodScene", "blood/scene", "scene.tick", "libopagent_scene.so")
    val home = library("bloodLibrary", "blood/app", "next.load", "libnext.so")
    home.configure {
        // scene_jni.c reads the scene's header.
        sources.from(root.file("blood/scene/host/scene.h"))
        // The packages it names, and the workspace that lets it.
        sources.from(root.file("blood/workspace.blood"))
        sources.from(root.file("blood/package.lock"))
        for (beside in listOf("blood/core", "blood/kit")) {
            sources.from(root.dir(beside).asFileTree.matching { include("**/*.blood") })
        }
    }
    return listOf(home, scene)
}
