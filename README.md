# comment-to-dm

**Your own ManyChat for Instagram comments. No fee per contact, and we already hit the limits so you don't have to.**

Someone comments on your reel. They get a DM with a button, follow you, tap, and the link lands in their inbox. You sleep.

It's a skill for Claude Code. You say "set it up for my Instagram", and Claude walks you through the whole thing.

I built it when my ManyChat bill was heading for $164 a month and new people had stopped getting my DMs. So I made my own bot, broke it, fixed it, and put everything I learned in here.

## Why this one

🚦 **The pace is tested on a real account.** Instagram doesn't tell you its real DM limit. I found mine the hard way: about 137 DMs in 45 minutes, and it stopped me. At 60 an hour it ran for three hours without a single refusal. That's the pace you get out of the box.

🧠 **It knows when to back off.** When Instagram says "too fast", trying again only makes it worse. So the bot rests 1 hour, then 2, 4 and 8, and everyone keeps their place in the queue. (Meta gives you 7 days to answer a comment.)

✅ **It checks if they follow you, properly.** Instagram shows a new follow up to 70 seconds late, so a simple check tells real followers "you don't follow me". This bot knows that. It asks once, nicely, and the next tap gets the link.

⚡ **Tap to link in 15 seconds.** Measured on a live account. My first version took 82, and it felt broken.

🆕 **It works with new Meta apps.** Apps made since October 2026 use a different login, and a lot of older guides stop there. I went through the whole path on a brand new app: setup, comment, DM, tap, follow check, link.

🙅 **It reads the room.** "Don't DM me" gets no DM. Questions and complaints go on a list for you. One DM per person per reel, even if they comment ten times.

🧪 **Dry run first.** You see exactly what it would send before anything goes out.

🔒 **Official Meta API only.** No scraping, no browser tricks, no Instagram password. Your keys stay with you, and Claude never asks for them.

## What it costs
| | |
|---|---|
| Meta's API | free |
| Extra contacts | free, there's no contact limit to pay for |
| The cloud it runs on | the free plan on [Modal](https://modal.com) includes $30 of computing a month, and this bot running nonstop would use about $5 of that |

Modal needs a payment card on file, so set a spend limit there. Your computer can be off.

## Install
```bash
git clone https://github.com/krisuuu2/comment-to-dm-skill ~/.claude/skills/comment-to-dm
```
Start a new Claude Code session and say:

> Use the comment-to-dm skill and set it up for my Instagram.

Claude goes through [SETUP.md](SETUP.md) with you. Most of it is clicking in Meta's dashboard. If Claude has a browser, it does most of the clicks. You sign in, paste the secrets and approve things yourself.

## After that
> New reel: (address). Send them this link: (link).

> How's the bot doing?

> Answer the comments from the last three days too.

## What it can't do
- **It can't promise that Instagram never limits you.** The real limit isn't public and differs per account. The pace is careful, not magic.
- It's not instant like ManyChat, because it looks for taps every few seconds instead of getting a call from Meta.
- It can't DM people just for following you. Meta gives that only to ManyChat.
- No email capture, no flows, no TikTok. One job, done well.

My own account has run on this method since 27 December 2026, on an older Meta app. On a new app I've done the full path once, so start with a dry run.

## Thanks
[fewchat](https://github.com/jasonc00person/fewchat), [openreply](https://github.com/diwennee/openreply) and [chatmany](https://github.com/ryanlaiyanip-ctrl/chatmany) shared what they learned about Meta's new login and limits. If you want a full app with a dashboard, look at those. The code here is my own.

## License
MIT. Not connected with Meta or ManyChat.
