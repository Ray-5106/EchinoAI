# EchinoAI Android app

A small Android app that opens the online EchinoAI app full-screen, with its own name and icon.
The staging runs on the server, so the phone needs internet.

- **Link it opens:** `app/src/main/res/values/strings.xml` → `app_url`
- **Build:** happens on GitHub automatically (Actions → "Build Android APK") whenever anything in `android/` changes
- **Download:** Releases → `apk-latest` → `EchinoAI.apk` (or Actions → latest run → Artifacts)
- **Install:** open the `.apk` on the phone and allow "Install unknown apps" for the browser or file manager when Android asks

Needs Android 8.0 or newer.
