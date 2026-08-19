plugins { id("com.android.application") }

android {
    namespace = "com.example.legacy"
    compileSdk = 33

    defaultConfig {
        applicationId = "com.example.legacy"
        minSdk = 21
        targetSdk = 33
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }
}
