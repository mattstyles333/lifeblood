import org.gradle.api.DefaultTask
import org.gradle.api.Project
import org.gradle.api.file.DirectoryProperty
import org.gradle.api.file.RegularFileProperty
import org.gradle.api.tasks.InputFile
import org.gradle.api.tasks.OutputDirectory
import org.gradle.api.tasks.PathSensitive
import org.gradle.api.tasks.PathSensitivity
import org.gradle.api.tasks.TaskAction
import org.gradle.api.tasks.TaskProvider

/** The shell's `Theme`, made from the rows in `blood/kit/themes.blood`. A row it can't read fails the build. */
abstract class ThemeList : DefaultTask() {
    @get:InputFile @get:PathSensitive(PathSensitivity.NONE) abstract val rows: RegularFileProperty
    @get:OutputDirectory abstract val output: DirectoryProperty

    @TaskAction
    fun make() {
        val lines = rows.get().asFile.readLines().map { it.trim() }.filter { it.startsWith("ThemeRow {") }
        val row = Regex(
            """ThemeRow \{ theme: \.(\w+), wire: "([a-z]+)", kind: (\d+), still: (\d+), title: "([^"$\\]+)", """ +
                """about: "[^"]*", group: \.\w+, stage: \.\w+, ready: (true|false), days: (?:true|false), """ +
                """ground: 0x([0-9A-F]{6}), day_ground: 0x([0-9A-F]{6}), at: (?:PLACE|Place \{[^}]*\}) \},?""",
        )
        // The first such line is the struct itself.
        val entries = lines.filter { "theme: ." in it }.map { line ->
            val (name, wire, kind, still, title, ready, ground, day) =
                requireNotNull(row.matchEntire(line)) { "themes.blood: can't read the row: $line" }.destructured
            "    ${name.uppercase()}(\"$wire\", $kind, $still, \"$title\", $ready, 0xFF$ground.toInt(), 0xFF$day.toInt())"
        }
        require(entries.isNotEmpty()) { "themes.blood: no rows" }
        val to = output.get().asFile.resolve("com/folio/launcher/next").apply { mkdirs() }
        to.resolve("Theme.kt").writeText(
            """package com.folio.launcher.next

/**
 * The looks, from `blood/kit/themes.blood`. [scene] is the scene's own number for its kind; [still] the id its picture
 * has in Settings; [title] the name the owner reads; [ready] whether it may be shown at all.
 */
enum class Theme(
    val wire: String,
    val scene: Int,
    val still: Int,
    val title: String,
    val ready: Boolean,
    private val night: Int,
    private val day: Int,
) {
""" + entries.joinToString(",\n") + """;

    /** What shows behind everything: splash, window and a home with no scene. */
    fun ground(day: Boolean): Int = if (day) this.day else night

    companion object {
        fun of(wire: String?): Theme = entries.firstOrNull { it.wire == wire } ?: SIGNAL
    }
}
""",
        )
    }
}

/**
 * Registers the task that makes `Theme`. Each module that compiles next/'s Kotlin adds its output to its Kotlin
 * sources.
 */
fun Project.themeList(): TaskProvider<ThemeList> = tasks.register("themeList", ThemeList::class.java) {
    rows.set(rootProject.layout.projectDirectory.file("blood/kit/themes.blood"))
    output.set(layout.buildDirectory.dir("generated/themes"))
}
