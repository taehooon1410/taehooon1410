plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.selfadb.app"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.selfadb.app"
        // 무선 디버깅(페어링 코드 방식)은 Android 11(API 30)부터 지원
        minSdk = 30
        targetSdk = 34
        versionCode = 1
        versionName = "0.1.0"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    packaging {
        jniLibs {
            // libadb.so 를 실행 파일로 쓰기 위해 nativeLibraryDir 에 실제 파일로 풀어 둔다
            useLegacyPackaging = true
        }
    }
}
