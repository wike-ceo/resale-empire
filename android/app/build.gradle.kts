import java.util.Properties
plugins {
    id("com.android.application") version "8.7.3"
    id("org.jetbrains.kotlin.android") version "2.0.21"
    id("org.jetbrains.kotlin.plugin.compose") version "2.0.21"
}

android {
    namespace = "es.resale.empire"
    compileSdk = 35
    defaultConfig {
        applicationId = "es.resale.empire"
        minSdk = 28
        targetSdk = 35
        versionCode = 10
        versionName = "1.2.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }
    buildTypes {
        debug { applicationIdSuffix = ".debug" }
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"))
        }
    }
    buildFeatures { compose = true; buildConfig = true }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    lint { abortOnError = true }
}

dependencies {
    val bom = platform("androidx.compose:compose-bom:2024.12.01")
    implementation(bom)
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-core")
    implementation("androidx.activity:activity-compose:1.10.0")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")
    implementation("androidx.work:work-runtime-ktx:2.10.0")
    implementation("androidx.datastore:datastore-preferences:1.1.2")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("io.coil-kt:coil-compose:2.7.0")
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20240303")
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.9.0")
    testImplementation("com.squareup.okhttp3:mockwebserver:4.12.0")
    androidTestImplementation(bom)
    androidTestImplementation("androidx.compose.ui:ui-test-junit4")
    androidTestImplementation("androidx.test:runner:1.6.2")
}

// A new ephemeral origin must not reuse a prior "up-to-date" test result.
tasks.withType<Test>().configureEach {
    inputs.property("labPath", providers.environmentVariable("RESALE_TEST_LAB").orElse(""))
}

// Opt in only for the native rendering lab. The APK never depends on Robolectric.
if (providers.gradleProperty("commercialRender").isPresent) {
    android.testOptions.unitTests.isIncludeAndroidResources = true
    android.sourceSets["test"].java.srcDir("src/renderTest/java")
    dependencies {
        testImplementation("org.robolectric:robolectric:4.14.1")
        testImplementation("androidx.compose.ui:ui-test-junit4:1.7.6")
    }
    tasks.withType<Test>().configureEach {
        maxHeapSize = "3g"
        systemProperty("robolectric.dependency.repo.url", "https://repo.maven.apache.org/maven2")
        listOf("javax.net.ssl.trustStore","https.proxyHost","https.proxyPort").forEach { key ->
            System.getProperty(key)?.let { systemProperty(key, it) }
        }
        outputs.dir("build/refined-renders")
    }
}

// No Firebase SDK or identifiers in the personal build unless explicitly configured.
val firebaseFile = providers.gradleProperty("firebaseConfig").orNull
val pushSources = if (firebaseFile == null) "plain" else "firebase"
android.sourceSets["main"].java.srcDir("src/$pushSources/java")
if (firebaseFile != null) {
    val source = file(firebaseFile).canonicalFile
    require(!source.toPath().startsWith(rootDir.parentFile.canonicalFile.toPath())) {
        "Guarda la configuración de cliente fuera del repositorio"
    }
    val config = Properties().apply { source.inputStream().use { load(it) } }
    require(config.stringPropertyNames() == setOf("google_app_id", "google_api_key", "project_id", "gcm_defaultSenderId")) {
        "Solo se admiten las cuatro propiedades públicas del cliente Android"
    }
    listOf("google_app_id", "google_api_key", "project_id", "gcm_defaultSenderId").forEach { key ->
        val value = requireNotNull(config.getProperty(key))
        require(value.matches(Regex("[a-zA-Z0-9:_-]{1,160}")))
        android.defaultConfig.resValue("string", key, value)
    }
    listOf("debug","release").forEach { android.sourceSets[it].manifest.srcFile("src/firebase/AndroidManifest.xml") }
    dependencies {
        implementation("com.google.firebase:firebase-messaging:24.1.1")
        implementation("org.jetbrains.kotlinx:kotlinx-coroutines-play-services:1.9.0")
    }
}
