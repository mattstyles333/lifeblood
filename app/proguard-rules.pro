# R8 is on for release. kotlinx.serialization ships its own consumer rules, and every
# decode here uses the compile-time serializer (decodeFromString<T>), so nothing is found
# by reflection. These keeps are belt and braces for the generated serializers.

-keepattributes *Annotation*, InnerClasses, Signature
-keepclassmembers class ** {
    @kotlinx.serialization.Required <fields>;
}
-keep,includedescriptorclasses class com.folio.launcher.**$$serializer { *; }
-keepclassmembers class com.folio.launcher.** {
    *** Companion;
}
# Shizuku instantiates ShellUserService reflectively in a separate shell app_process.
-keep public class com.folio.launcher.power.shizuku.ShellUserService {
    public <init>();
    public <init>(android.content.Context);
    *;
}
-keep class rikka.shizuku.** { *; }
-keep class moe.shizuku.** { *; }
-dontwarn org.slf4j.**
# The Blood home, in Opagent Next and (from 3.0) in Opagent: this one file serves both. Its libraries find these by
# name (RegisterNatives, FindClass, GetStaticMethodID, Java_ exports), which R8 cannot see; one missing or renamed
# name shows only on the phone. .github/check-apk.sh checks the APK: add a new lookup there and here.
# Blood's own Java view, vendored: whole.
-keep class org.bloodlang.ui.** { *; }
# The shell: only what the libraries name. All natives, used or not, because one missing fails the whole RegisterNatives.
-keep class com.folio.launcher.next.Bridge {
    public static void command(byte[]);
    public static void panels(float[]);
    native <methods>;
}
-keep class com.folio.launcher.next.Scene {
    native <methods>;
}
-keep class com.folio.launcher.next.SceneFigures {
    native <methods>;
}
