# What we learned the hard way

"Ours" = seen on the author's own account in December 2026, on an older app with Instagram login unless it says new app. "Reported" = other makers' public notes, linked. "Docs" = Meta's own pages.

## Pace
- Ours: about 137 first DMs in 45 minutes, then error 613 / 2534040. After an hour's rest, 60 an hour ran for three hours with no refusal. That is one account and one evening, so treat it as a careful start and not as a rule.
- Reported: about 300 new conversations an hour, then 2534001 ("the thread does not exist"). Trying again every few minutes led to a wider block. ([fewchat](https://github.com/jasonc00person/fewchat))
- Docs: 750 private replies an hour per account.
- People you already talk to are not the problem. The limit is on starting new conversations.

## Reading comments
- Ours: an unpublished app gets `data: []` and no error, even on a reel with 190 comments. Publishing fixed it at once, without App Review. ([same thing here](https://github.com/diwennee/openreply/issues/64))
- Ours: your own replies are in the same flat list, with `parent_id`. Asking for `replies{from}` does not show them, so a bot that relies on it answers people twice.

## Button taps
- Ours: taps show up in the conversation as normal text, so reading conversations is enough.
- Reported: on Unified login the webhook for taps and DMs often never arrives, although comment webhooks do, and the conversation still shows the tap within seconds. ([138](https://github.com/diwennee/openreply/issues/138), [141](https://github.com/diwennee/openreply/issues/141)) That is why this bot reads conversations and has no webhook.

## The new login (apps since October 2026)
- Reported: without `business_management` the login works and then every call fails with 100/33. ([104](https://github.com/diwennee/openreply/issues/104))
- Reported: DMs sent as the account count against the app's own budget, about 200 calls an hour. Sent through the linked Page with the Page's token they don't: 3,000 calls in 6 minutes without a refusal. Ours, 31 December 2026: 60 reads of the conversations through the Page moved its usage counter by nothing (it stayed at 1%). Follow checks stay on the app's budget, so this bot does at most 3 a minute there. ([issue](https://github.com/jasonc00person/fewchat/issues/1))

- Ours, 31 December 2026, new app: login, reading posts and reading comments worked without any tester invite.
- Ours, same day: reading DMs gave 403 / code 200, "The account owner has disabled access to Instagram Direct Messaging Outside of Instagram App". It's a switch in the Instagram app, see SETUP.md step 2.
- Ours, same day, on a second account: comment, DM through the Page, tap, follow reminder, link. All of it worked on the new app.

## Following
- Meta shows whether somebody follows you only after they wrote to you or tapped a button. So it takes two steps.
- Reported, and the same for us: a fresh follow shows up 20 to 70 seconds late. We first waited a minute and looked again before saying "I can't see it". In the test that felt broken: 82 seconds of silence after a tap. Now the bot answers at once and says that Instagram may just be slow.
- Ours, same day: with fast reading the link came 15 seconds after the tap. Most of that is Meta: reading 5 conversations takes about 6 seconds, the follow check about 1.
- One reminder is enough. After that the bot sends the link anyway. Nobody should get stuck because Instagram is slow.
- A DM to everyone who follows you is not possible here. Meta gives that only to ManyChat.

## Who gets a DM
- Ours: people do write "don't dm me" under a reel. A rule that only looks for the word "dm" would have written to them. Anything that sounds like a no goes to a person, and so do long comments and replies to other viewers.

## Messages
- One private reply per comment, within 7 days. After that you can write only if they answered in the last 24 hours. (Docs)
- Send the DM first and the public "check your DMs" second. The other way round it can be a lie.
- Mark a comment as done only after it was handled. The first version did it before, and one error lost the person for good.
