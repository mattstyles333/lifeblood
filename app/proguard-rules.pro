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
# The Blood home. Its libraries find these classes and methods by name (RegisterNatives, FindClass, Java_ exports),
# which R8 cannot see; one missing or renamed name loses the whole home. .github/check-apk.sh checks the APK.
-keep class org.bloodlang.ui.** { *; }
-keep class com.folio.launcher.next.** { *; }
