# comment-to-dm

Someone comments on your reel, gets a DM with a button, follows you, and gets the link. This is a skill for Claude Code that sets up your own bot for it, so you don't pay a tool per contact.

I built it when my ManyChat bill was heading for $164 a month. I had hit 5,000 active contacts, new people stopped getting my DMs, and I used it for this one job.

- **Official Meta API only.** No scraping, no browser tricks, no password.
- **Runs in the cloud.** Your computer can be off.
- **Careful pace from the start.** One new DM a minute. When Instagram says stop, it rests by itself and nobody in the queue is lost.
- **Works with new Meta apps.** Since October 2026 they use a different login that breaks a lot of older guides.
- **Dry run first.** It shows you what it would send before it sends anything.

## Install
```bash
git clone https://github.com/krisuuu2/comment-to-dm-skill ~/.claude/skills/comment-to-dm
```
Start a new Claude Code session and say:

> Use the comment-to-dm skill and set it up for my Instagram.

Claude goes through [SETUP.md](SETUP.md) with you. Most of it is clicking in Meta's dashboard. You sign in, paste the secrets and approve things yourself.

## After that
> New reel: (address). Send them this link: (link).

> How's the bot doing?

> Answer the comments from the last three days too.

## What it costs
Meta's API is free. The bot runs on [Modal](https://modal.com), where the free plan includes $30 of computing a month. By Modal's prices, a bot this small running nonstop would use about $5 of that. Modal needs a payment card on file, so set a spend limit there.

## What it can't do
- **It isn't instant.** In my test the link came 15 seconds after the tap. ManyChat is faster, because Meta calls it the moment somebody taps.
- **It can't promise that Instagram never limits you.** Meta doesn't publish the real limit. One a minute was fine on my account after a faster pace got stopped.
- It can't DM people just for following you. Meta gives that only to ManyChat.
- No email capture, no flows, no TikTok. One job.
- Questions, complaints and "please don't DM me" aren't answered automatically. You get a list. Simple word rules decide, so look through it now and then.

My own account runs on an older Meta app. I also went through the whole path once on a new app, on 31 December 2026: setup, comment, DM, tap, follow reminder, link. It hasn't run for weeks on a new app yet, so start with a dry run.

## Thanks
[fewchat](https://github.com/jasonc00person/fewchat), [openreply](https://github.com/diwennee/openreply) and [chatmany](https://github.com/ryanlaiyanip-ctrl/chatmany) shared what they learned about Meta's new login and limits. If you want a full app with a dashboard, look at those. The code here is my own.

## License
MIT. Not connected with Meta or ManyChat.
