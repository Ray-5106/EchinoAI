# EchinoAI Android app

The EchinoAI website (`web/`) bundled inside an Android app. The screens load instantly from the app itself; only
the data goes to the EchinoAI API on the Raspberry Pi.

- **Server:** `app/src/main/res/values/strings.xml` → `server_url` (the Pi's Tailscale Funnel link). Can also be
  changed inside the app: tap the dot at the top right. On the same Wi-Fi/hotspot `http://<Pi IP>:8000` works too.
- **Build:** GitHub Actions → "Build EchinoAI phone app" runs on every change to `android/` or `web/` on the `web` branch.
- **Download:** Releases → `app-latest` → `EchinoAI.apk` (install directly) and `EchinoAI.aab` (Google Play).
- **Install the APK:** open it on the phone and allow "Install unknown apps" when Android asks. Android 8.0+.
- **Case report PDF:** "Download case report (PDF)" opens Android's print dialog → Save as PDF.

## Signed .aab for Google Play

Repo → Settings → Secrets and variables → Actions → New repository secret, add all four:

| Secret | Value |
|---|---|
| `ECHINOAI_KEYSTORE_B64` | contents of `upload-keystore.b64.txt` |
| `ECHINOAI_KEYSTORE_PASSWORD` | from `KEY_INFO.txt` |
| `ECHINOAI_KEY_ALIAS` | `echinoai-upload` |
| `ECHINOAI_KEY_PASSWORD` | from `KEY_INFO.txt` |

Then Actions → "Build EchinoAI phone app" → Run workflow. Keep the upload key backed up privately: every Play
update must be signed with it. Never commit the keystore to the repo.
