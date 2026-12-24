#!/usr/bin/env python3
"""Scaffold a minimal WebView Android project around downloaded web assets.

Reads the build payload JSON and emits a complete Gradle project at TARGET:
  app/src/main/AndroidManifest.xml
  app/src/main/java/<pkg>/MainActivity.kt
  app/build.gradle.kts
  settings.gradle.kts
  gradle.properties
"""
import json
import os
import sys

def write(path: str, content: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)

def write_icon(res_dir: str, icon_url: str) -> None:
    """Emit a valid launcher icon set. A vector adaptive icon keeps the build
    working even with no custom icon; the user's PNG replaces it when present."""
    write(f'{res_dir}/values/colors.xml',
          '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
          '    <color name="ic_launcher_background">#0B0B10</color>\n</resources>\n')
    write(f'{res_dir}/drawable/ic_launcher_foreground.xml',
          '<?xml version="1.0" encoding="utf-8"?>\n'
          '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
          '    android:width="108dp" android:height="108dp"\n'
          '    android:viewportWidth="108" android:viewportHeight="108">\n'
          '    <path android:fillColor="#8B5CF6"\n'
          '        android:pathData="M54,24 L84,54 L54,84 L24,54 Z"/>\n</vector>\n')
    write(f'{res_dir}/mipmap-anydpi-v26/ic_launcher.xml',
          '<?xml version="1.0" encoding="utf-8"?>\n'
          '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
          '    <background android:drawable="@color/ic_launcher_background"/>\n'
          '    <foreground android:drawable="@drawable/ic_launcher_foreground"/>\n'
          '</adaptive-icon>\n')
    if icon_url:
        try:
            import urllib.request
            os.makedirs(f'{res_dir}/mipmap-hdpi', exist_ok=True)
            tmp = '/tmp/void_icon.png'
            urllib.request.urlretrieve(icon_url, tmp)
            with open(tmp, 'rb') as src, open(f'{res_dir}/mipmap-hdpi/ic_launcher.png', 'wb') as dst:
                dst.write(src.read())
        except Exception as e:
            print(f'icon download failed ({e}); using vector fallback')

def main() -> None:
    payload_path, target = sys.argv[1], sys.argv[2]
    with open(payload_path, encoding='utf-8') as f:
        p = json.load(f)

    pkg = p['package_name']
    pkg_path = pkg.replace('.', '/')
    app_name = p['app_name']
    min_sdk = int(p['min_sdk'])
    target_sdk = int(p['target_sdk'])
    version_code = int(p['version_code'])
    version_name = p['version_name']
    orientation = p.get('orientation', 'portrait')
    orientation_attr = 'portrait' if orientation == 'portrait' else 'landscape'
    raw_perms = p.get('permissions', [])
    if isinstance(raw_perms, str):
        raw_perms = json.loads(raw_perms) if raw_perms.strip() else []
    permissions = raw_perms
    site_url = p.get('site_url', '')

    # Permission -> manifest entry. INTERNET is always required for web assets.
    perm_entries = ['android.permission.INTERNET']
    allowed = {
        'CAMERA': 'android.permission.CAMERA',
        'RECORD_AUDIO': 'android.permission.RECORD_AUDIO',
        'ACCESS_FINE_LOCATION': 'android.permission.ACCESS_FINE_LOCATION',
        'READ_EXTERNAL_STORAGE': 'android.permission.READ_EXTERNAL_STORAGE',
        'WRITE_EXTERNAL_STORAGE': 'android.permission.WRITE_EXTERNAL_STORAGE',
        'VIBRATE': 'android.permission.VIBRATE',
        'POST_NOTIFICATIONS': 'android.permission.POST_NOTIFICATIONS',
    }
    for perm in permissions:
        entry = allowed.get(perm)
        if entry and entry not in perm_entries:
            perm_entries.append(entry)
    perm_lines = '\n'.join(f'    <uses-permission android:name="{e}" />' for e in perm_entries)

    uses_camera = 'CAMERA' in permissions or 'RECORD_AUDIO' in permissions
    camera_feature = ''
    if uses_camera:
        camera_feature = (
            '  <uses-feature android:name="android.hardware.camera" android:required="false" />\n'
        )

    # For URL-source projects the WebView loads the live site directly.
    load_url = site_url if p.get('source_type') == 'url' else 'file:///android_asset/index.html'

    manifest = f'''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">

{perm_lines}
{camera_feature}
  <application
      android:label="@string/app_name"
      android:icon="@mipmap/ic_launcher"
      android:allowBackup="true"
      android:usesCleartextTraffic="true"
      android:theme="@style/Theme.App">

    <activity
        android:name=".MainActivity"
        android:exported="true"
        android:screenOrientation="{orientation_attr}"
        android:configChanges="orientation|screenSize|keyboardHidden"
        android:windowSoftInputMode="adjustResize">
      <intent-filter>
        <action android:name="android.intent.action.MAIN" />
        <category android:name="android.intent.category.LAUNCHER" />
      </intent-filter>
    </activity>
  </application>
</manifest>
'''

    activity = f'''package {pkg}

import android.annotation.SuppressLint
import android.os.Bundle
import android.view.View
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity

class MainActivity : AppCompatActivity() {{

    private lateinit var webView: WebView

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {{
        super.onCreate(savedInstanceState)
        webView = WebView(this)
        setContentView(webView)

        webView.settings.apply {{
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = true
            allowContentAccess = true
            loadWithOverviewMode = true
            useWideViewPort = true
        }}

        webView.webChromeClient = WebChromeClient()
        webView.webViewClient = WebViewClient()
        webView.visibility = View.VISIBLE

        webView.loadUrl("{load_url}")

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {{
            override fun handleOnBackPressed() {{
                if (webView.canGoBack()) webView.goBack() else finish()
            }}
        }})
    }}
}}
'''

    build_gradle = f'''plugins {{
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}}

android {{
    namespace = "{pkg}"
    compileSdk = {target_sdk}

    defaultConfig {{
        applicationId = "{pkg}"
        minSdk = {min_sdk}
        targetSdk = {target_sdk}
        versionCode = {version_code}
        versionName = "{version_name}"
    }}

    signingConfigs {{
        create("release") {{
            storeFile = file("../release.keystore")
            storePassword = System.getenv("APK_KEYSTORE_PASSWORD")
            keyAlias = System.getenv("APK_KEY_ALIAS")
            keyPassword = System.getenv("APK_KEY_PASSWORD")
        }}
    }}

    buildTypes {{
        release {{
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("release")
        }}
    }}

    compileOptions {{
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }}
}}

dependencies {{
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.activity:activity-ktx:1.9.0")
}}
'''

    settings_gradle = '''pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositories {
        google()
        mavenCentral()
    }
}
rootProject.name = "VOIDApp"
include(":app")
'''

    gradle_props = '''org.gradle.jvmargs=-Xmx2048m
android.useAndroidX=true
android.nonTransitiveRClass=true
org.gradle.workers.max=4
'''

    strings = f'''<resources>
    <string name="app_name">{app_name}</string>
</resources>
'''

    theme = '''<resources>
    <style name="Theme.App" parent="Theme.AppCompat.DayNight.NoActionBar">
        <item name="android:windowBackground">@android:color/white</item>
    </style>
</resources>
'''

    layout = f'''<?xml version="1.0" encoding="utf-8"?>
<WebView xmlns:android="http://schemas.android.com/apk/res/android"
    android:id="@+id/webview"
    android:layout_width="match_parent"
    android:layout_height="match_parent" />
'''

    # Gradle wrapper is provided by the runner (gradle wrapper task) — declare
    # the wrapper properties so ./gradlew works.
    wrapper_props = f'''distributionBase=GRADLE_USER_HOME
distributionPath=wrapper/dists
distributionUrl=https\\://services.gradle.org/distributions/gradle-8.7-bin.zip
zipStoreBase=GRADLE_USER_HOME
zipStorePath=wrapper/dists
'''

    root_gradle = '''plugins {
    id("com.android.application") version "8.5.0" apply false
    id("org.jetbrains.kotlin.android") version "1.9.24" apply false
}
'''

    pkg_dir = f'{target}/app/src/main/java/{pkg_path}'
    res_dir = f'{target}/app/src/main/res'
    write(f'{pkg_dir}/MainActivity.kt', activity)
    write(f'{target}/app/src/main/AndroidManifest.xml', manifest)
    write(f'{target}/app/build.gradle.kts', build_gradle)
    write(f'{target}/settings.gradle.kts', settings_gradle)
    write(f'{target}/gradle.properties', gradle_props)
    write(f'{target}/build.gradle.kts', root_gradle)
    write(f'{target}/gradle/wrapper/gradle-wrapper.properties', wrapper_props)
    write(f'{res_dir}/values/strings.xml', strings)
    write(f'{res_dir}/values/themes.xml', theme)
    write(f'{res_dir}/layout/activity_main.xml', layout)
    write_icon(res_dir, p.get('icon_url', ''))

    print('scaffold complete')

if __name__ == '__main__':
    main()
