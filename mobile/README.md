# Member app (Flutter)

Android and iOS app for members. It loads its branding (name, colours, logo, fees) from the server at start-up.

## Easiest: let GitHub build it

You do not need Flutter on your computer. Push the project to GitHub and run the **Build platform and app** workflow (Actions tab). It creates the Android project, checks the code, runs the tests and gives you an `.apk` and a Play Store `.aab`. See the main README.

## Set up on your own computer

1. Install Flutter 3.22 or newer: https://docs.flutter.dev/get-started/install
2. Generate the Android and iOS folders with your package ID and app name:
   ```bash
   cd mobile
   ./tool/setup_platforms.sh com.yourbrand.network "Your Brand"
   ```
   This also adds the camera permission (QR check-in), internet permission, minimum Android version 21 and the iOS camera message.
3. App icon: add `assets/icon.png` (1024×1024), then `dart run flutter_launcher_icons`.

## Run against your local server

Start the backend (see the main README) with `--host 0.0.0.0`, then:

```bash
# Android emulator (10.0.2.2 is your computer)
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:5000
# Real phone on the same Wi-Fi
flutter run --dart-define=API_BASE_URL=http://192.168.1.20:5000
```

Android blocks plain `http://` in release builds. For local testing on a real phone use a debug build (above), HTTPS, or set up with `ALLOW_HTTP=1 ./tool/setup_platforms.sh ...`.

## Build for the stores

```bash
flutter build appbundle --release --dart-define=API_BASE_URL=https://api.yourbrand.in --dart-define=APP_NAME="Your Brand"
flutter build ipa --release --dart-define=API_BASE_URL=https://api.yourbrand.in --dart-define=APP_NAME="Your Brand"
```

## iPhone app

The same Flutter code builds the iPhone app. GitHub checks that it builds on every push (the `ios` job), but an iPhone app must be signed before it can be installed, and that needs:

1. An Apple Developer account in the company's name (US$99 a year): https://developer.apple.com/programs/
2. A Mac with Xcode, or a cloud build service such as Codemagic if you have no Mac.
3. On the Mac: run `./tool/setup_platforms.sh com.yourbrand.network "Your Brand"`, open `ios/Runner.xcworkspace` in Xcode, choose your team under Signing & Capabilities, then:
   ```bash
   flutter build ipa --release --dart-define=API_BASE_URL=https://api.yourbrand.in --dart-define=APP_NAME="Your Brand"
   ```
4. Upload the `.ipa` with Xcode or Transporter to App Store Connect, test it with TestFlight, then submit for review.

Apple asks for a privacy policy link, a demo login for the reviewer (a demo member phone number) and screenshots.

## Screens

| Tab / screen | What it does |
|---|---|
| Login | Mobile number → SMS code |
| Home | Score, stats, next meeting, membership status, quick actions |
| Members | Search own chapter or whole network; profile with call, WhatsApp, give referral, log 1-2-1 |
| Referrals | Received / given; update status; closing a referral logs the business value |
| Meetings | Upcoming and past meetings with your attendance; QR or code check-in |
| Profile | Edit profile, membership & payments (Razorpay or UPI), notifications, support, log out |
| My ROI | Fees paid against business received, by month and by who sent it |
| My programme | Udyamini / Yuva participants: mentor contact, progress, results, report a result. Mentors see their mentees |
| Customer enquiries | Leads from the public directory: call, WhatsApp, mark won/lost; show or hide yourself in the directory |

## Code layout

```
lib/
  main.dart            app start, theme from server colours
  config.dart          API_BASE_URL and APP_NAME (build-time)
  api.dart             JSON client
  app_state.dart       config, login token, current member
  util.dart            formatting, loader, pills, helpers
  screens/             one file per screen
```

Note: this app was written without a Flutter compiler available. The GitHub workflow runs `flutter analyze` and a full build on every push. If a package update causes an error there, the log names the file and line.
