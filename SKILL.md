---
name: comment-to-dm
description: Set up and run your own Instagram comment-to-DM bot (someone comments on a reel, gets a DM with a button, follows, gets the link) on the official Meta API and Modal, instead of paying for a tool like ManyChat. Use for "comment to DM", "ManyChat alternative", "send the link to people who comment", "add my new reel to the bot", "why did nobody get the DM", or when Instagram stops a bot for sending too fast.
---

# comment-to-dm

One Python file on Modal checks the person's own Instagram once a minute and answers comments. After a DM or a tap it looks every few seconds for 10 minutes (new apps only), so people don't wait for their link. No database, no dashboard: you are the dashboard.

- `config.json`: reels, links, texts, pace. You edit it.
- `.env`: keys. **The person fills it in. Never read it, print it, or ask for its values in chat.**
- `bot.py`: the bot. `test_bot.py`: its logic against a fake Instagram.

## Set it up
Follow [SETUP.md](SETUP.md) in order, one step at a time, in plain words. With a browser tool, do the clicks in Meta's dashboard yourself. Leave these to the person: signing in, secrets, terms, Meta's sharing screen, accepting the tester invite, and publishing the Meta app.

`"live": false` means nothing is sent. Set it to `true` only when all of this is done:
1. `python test_bot.py` prints `OK`.
2. `modal run bot.py::status` shows no `FAIL`.
3. A comment from a second account shows up under "what it would have sent".
4. Any other comment tool on this account is switched off. Two bots means two DMs, and Instagram lets only one tool answer in a thread.
5. The person said yes to going live.

Then test one real comment from the second account, all the way to the link, before any reel goes out.

## Every day
| They say | You do |
|---|---|
| "New reel, here's the link" | add it under `reels` in `config.json`, `modal deploy bot.py`. People who already commented since the bot went live get the DM too |
| "Is it working?" | `modal run bot.py::status` |
| "Answer the older comments too" | `modal run bot.py::backlog --days 3`. Say how long the queue takes at the current pace first |
| "Change the text" | `texts` in `config.json`, deploy |
| "Stop it" | `modal app stop comment-to-dm` |

`status` also lists comments a person should answer, such as questions and complaints. Draft answers if asked. Don't post them without a yes.

On Windows, put `PYTHONUTF8=1` in front of `modal deploy`, or the emoji in its output can crash it.

## The pace
The default is **1 first DM a minute, 60 an hour**. Where it comes from:

- On 27 December 2026 Instagram stopped the author's account after about 137 first DMs in 45 minutes. At 60 an hour it then ran for three hours without being stopped.
- Another maker reports Instagram refusing new conversations at about 300 an hour on his account.
- Meta's documented limit is 750 private replies an hour. The real one is lower, isn't published, and differs per account.

So 60 an hour is careful, not guaranteed. Never promise that it can't be limited.

- Leave `dms_per_minute` at 1 for the first week. Go to 2 only after a week with no pause, and only if the queue really gets too long.
- When Instagram says stop, the bot rests 1 hour, then 2, 4 and 8 if it happens again the same day. Everyone stays in the queue for 7 days. Don't restart, redeploy or raise the pace to get round it.
- If Instagram asks the person to confirm they're human, or warns them about the account: stop the bot, and let them sort it out in the app first.
- Never send DMs by driving a browser. Instagram suspends accounts for that, even after a handful of messages. This bot uses only the official API.
- Only people who commented get a message. Don't turn this into cold DMs or mass mailing.

## When something is wrong
| What you see | Why |
|---|---|
| `disabled access to Instagram Direct Messaging` | "Allow access to messages" is off in the Instagram app, see SETUP.md step 2 |
| comments exist, the bot sees none, no error | the Meta app isn't published, or the tester invite isn't accepted |
| `code 100/33` | the login configuration has no `business_management` |
| `code 4` within minutes | DMs don't go through the Facebook Page: connect again and share the Page |
| `613` or `2534001` | too fast. The bot is resting, leave it |
| `2534037`, not the thread owner | another tool still holds that conversation: switch it off, it lets go within a day |
| `10900` | that comment already got its one private reply. Normal |
| `code 190` | the login is dead: open the connect link again |
| "can't see the follow" although they follow | Instagram shows a new follow up to about 70 seconds late. The bot says so once, then sends the link after the next answer anyway |
| connected, then "not connected" after a break | Modal forgets saved data after 7 days without use: open the connect link again |
| `Invalid platform app` | wrong ID and secret pair for this kind of app, see SETUP.md step 3 |

More background: [references/what-we-learned.md](references/what-we-learned.md).
