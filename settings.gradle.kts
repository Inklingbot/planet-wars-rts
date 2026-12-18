plugins {
    // Let Gradle install missing JDK toolchains on the build/login node.
    id("org.gradle.toolchains.foojay-resolver-convention") version "0.8.0"
}

rootProject.name = "planet-wars-rts"
include("app")
