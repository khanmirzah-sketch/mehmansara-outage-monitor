# Mehmansara Outage Monitor

Scheduled monitor for planned electricity outages in the Mehmansara neighborhood of Qaemshahr, using https://mazandbot.ir/ghaemshahr.

## Scope and matching rules

The monitor reads the source schedule cards and their data-start, data-end, data-day, and address fields.

Included:
- Explicit records containing «کوی مهمانسرا».
- Explicit records containing «خیابان مهمانسرا».
- A «۲۰ متری مهمانسرا» record only when the same address also contains «خیابان ساری» and «نبش مهمانسرا».

It does not match an address merely because it contains the word «مهمانسرا». It does not infer that unrelated alleys belong to the target area.

## Schedule

GitHub Actions runs once every hour at minute 7, using the Asia/Tehran timezone. GitHub-hosted runners are temporary; no always-on server is required. Scheduled runs can be delayed or, during periods of high load, potentially dropped by GitHub.

## Configure Bale

1. In Bale, create a bot with @botfather.
2. Open the bot and send /start.
3. Add these repository Actions secrets under Settings → Secrets and variables → Actions:
   - BALE_BOT_TOKEN: the bot token from BotFather.
   - BALE_CHAT_ID: the private chat ID (or group/channel ID) where alerts should be delivered.
4. Never put either value in source files, issues, commits, or public logs.

The first run without both Bale secrets is a dry run: it checks the source and prints matching records but sends no message and does not update notification state.

## Notification behavior

- A single Bale message is sent when one or more new or changed target-area schedule entries appear.
- Repeated unchanged entries are suppressed using state/sent.json.
- A removed source record is not treated as a confirmed cancellation.
- Source or parsing failures fail the workflow; they are not reported as «no outage».
- The GitHub Actions GITHUB_TOKEN writes the non-secret notification state to this repository.

## Manual test

Use Actions → Mehmansara outage monitor → Run workflow. Before configuring Bale secrets, this performs a dry run only.
