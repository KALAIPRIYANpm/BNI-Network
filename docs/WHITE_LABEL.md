# Rebranding for a client

The platform is built as **one installation per brand**. Each client (or your own brand) gets its own server, database, admin panel and app build. Most of the branding is changed from the admin panel, with no code changes.

## 1. Change it from the admin panel (no code)

Admin → **Branding & settings**:

| Setting | Where it shows |
|---|---|
| Brand name, tagline | Website, admin panel, member app (title, login screen) |
| Logo (upload) | Website header, admin sidebar, app login screen |
| Primary and accent colours | Website, admin panel, whole member app theme |
| Support phone, email, WhatsApp | Website footer, app "Contact support" |
| Terms and privacy URLs | Website footer, application form, app profile |
| Annual and joining fee | Website, app payment screen, approval screen |
| Revenue splits (HQ / partner / chapter fund, joining, events) | Applied to every payment from then on |
| Late after (minutes) | Meeting check-in |
| UPI ID, Razorpay key ID | App payment screen |

The app downloads these settings each time it opens, so colours and name update without a new app release.

## 2. Things that need a new app build

The store listing name, app icon and package ID are fixed inside each app build.

1. **Package ID and name**: `cd mobile && ./tool/setup_platforms.sh com.clientbrand.network "Client Brand"`
2. **Icon**: put a 1024×1024 PNG at `mobile/assets/icon.png`, then `dart run flutter_launcher_icons`
3. **Server address and fallback name**:
   ```bash
   flutter build appbundle --release \
     --dart-define=API_BASE_URL=https://api.clientbrand.in \
     --dart-define=APP_NAME="Client Brand"
   flutter build ipa --release --dart-define=API_BASE_URL=https://api.clientbrand.in --dart-define=APP_NAME="Client Brand"
   ```
4. Publish under the **client's own** Google Play and Apple developer accounts (stores are strict about one company publishing many look-alike apps).

## 3. Per-client checklist

- [ ] New server (or new container) with its own `DATA_DIR` and `SECRET_KEY`
- [ ] Domain, e.g. `clientbrand.in` (website + admin) and HTTPS
- [ ] `flask --app wsgi create-admin ...` for the client's HQ login
- [ ] Branding & settings filled in, logo uploaded
- [ ] Categories reviewed (Admin → Categories: rename, add, switch off)
- [ ] Cities, partners and chapters added
- [ ] MSG91 SMS keys set (otherwise members can't receive login codes)
- [ ] Razorpay keys and webhook set (optional; UPI-with-reference works without it)
- [ ] Privacy policy and terms published (DPDP Act 2023)
- [ ] App built with the client's package ID, icon and API address
