# Setup

Do the steps in this order. `<URL>` is the address you get in step 1.

You need:
- an Instagram **professional** account (creator or business)
- a second Instagram account for testing, because an account can't DM itself
- a Facebook account
- Python 3.10 or newer
- a [Modal](https://modal.com) account. The free plan includes $30 of computing a month, but Modal wants a payment card on file

Meta moves buttons around. If a label isn't where it says here, look for the closest match on the same page.

## 1. Put the bot online
```bash
pip install modal requests fastapi
modal setup
cp config.example.json config.json
cp .env.example .env
```
1. In `config.json` fill in `username` and `contact_email` (it's shown on your public privacy page). Put one real reel and link under `reels`. Leave `"live": false`.
2. In `.env` type any random 16+ characters after `CONNECT_KEY=`. Leave the rest for later.
3. Run this:
```bash
modal secret create comment-to-dm --from-dotenv .env --force
modal deploy bot.py
```
It prints an address ending in `.modal.run`. That's your `<URL>`. Open `<URL>/privacy` to check that it works.

## 2. Link a Facebook Page
Your DMs go out through a Facebook Page. Without one, Meta stops them after about 200 calls an hour.

1. Open [business.facebook.com/settings](https://business.facebook.com/settings). Make a business portfolio if you have none (it's free).
2. **Accounts → Instagram accounts**: your account has to be there.
3. Click it and look at **Connected assets**: a Facebook Page has to be there. No Page? Make one under **Accounts → Pages**. It can stay empty.
4. In the Instagram app, on the account the bot will use: **Settings → Messages and story replies → Message controls → Connected tools**, switch on **Allow access to messages**. When it's off, the bot reads comments but no DMs, so it never sees that somebody tapped the button.

## 3. Create the Meta app
1. [developers.facebook.com](https://developers.facebook.com) → **My Apps → Create app**.
2. Use case: **Manage messaging & content on Instagram**. Pick your business portfolio. On **Create app** Meta asks for your Facebook password again: type it yourself, your AI agent can't do this part.
3. Open **Customize** on that use case and see which setup it offers:
   - **API setup with Unified login**: every app made since October 2026. Go on with step 4.
   - **API setup with Instagram login**: an older app. Go to "Older apps" at the bottom.

## 4. Permissions
**Use cases → Customize → Permissions and features**: click **Add** on all five: `business_management`, `pages_show_list`, `instagram_basic`, `instagram_manage_messages`, `instagram_manage_comments`. Nothing is added for you.

## 5. Login configuration
1. **API setup with Unified login → Register a new redirect URL**: `<URL>/callback`, then Save.
2. **Facebook Login for Business → Configurations → Create configuration** and go through the steps:
   - login variation **General**, no extra products
   - **System-user access token**, expiration **Never**
   - assets: **Pages** and **Instagram accounts**, with **Asset required** ticked under both. Leave ad accounts off
   - permissions: all five from step 4
3. Note the **Configuration ID** it shows at the end.

## 6. Publish
1. **App settings → Basic**: privacy policy `<URL>/privacy`, terms `<URL>/terms`, data deletion `<URL>/data-deletion`, any fitting category. Open all three pages in your browser right before you save, so the bot is awake when Meta checks them. If Meta still says the data deletion address isn't valid, it remembers the first failed check: add `?v=2` to the address and save again.
2. On the same page copy the **App ID** and **App secret** into `.env` yourself, and the Configuration ID after `META_CONFIG_ID=`.
3. **Publish** in the left menu. You don't need App Review for your own account.

Don't skip publishing. An unpublished app gets empty lists from Meta, with no error at all.

## 7. Tester invite (older apps)
On Unified login skip this step at first. Come back only if `status` in step 9 says Meta returns no comments.

1. **App roles → Roles → Add people → Instagram tester**: add your Instagram account.
2. On a computer, on instagram.com as that account: **Settings → Website permissions → Apps and websites → Tester invites → Accept**.

## 8. Connect
```bash
modal secret create comment-to-dm --from-dotenv .env --force
modal deploy bot.py
```
Open `<URL>/connect?key=` followed by your `CONNECT_KEY`. Meta asks what to share: pick the portfolio first (it may start on a wrong one), then **the Facebook Page linked to your Instagram** and your Instagram account. Tick only these two. After you confirm, wait for the last screen and click **Finish**, otherwise nothing gets saved. You should see "Connected".

## 9. Check, then go live
```bash
python test_bot.py
modal run bot.py::status
```
1. No `FAIL` in the status? Comment on the reel from your second account. Wait a minute and run `status` again: it shows what the bot would have sent.
2. Switch off any other comment tool on this account.
3. Set `"live": true`, run `modal deploy bot.py`, comment again from the second account, tap the button, get the link.

Comments from before you went live are left alone. To answer them too: `modal run bot.py::backlog --days 3`.

## Older apps (API setup with Instagram login)
Skip steps 2, 4 and 5. In `.env` leave `META_CONFIG_ID` empty.
1. On **API setup with Instagram login** click **Add all required permissions**.
2. Copy the **Instagram app ID** and **Instagram app secret** from this page into `.env`. The pair under App settings → Basic is a different one and won't work.
3. **Set up Instagram business login → Business login settings**: OAuth redirect URI `<URL>/callback`. Save.
4. Go on with step 6 (only points 1 and 3), then 7, 8 and 9. Ignore the "Generate token" button.
