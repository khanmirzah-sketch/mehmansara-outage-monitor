# Mehmansara Outage Monitor

Scheduled monitor for planned electricity outages in the Mehmansara neighborhood of Qaemshahr, using https://mazandbot.ir/ghaemshahr.

## Scope and matching rules

The monitor reads the source schedule cards and their data-start, data-end, data-day, and address fields.

Included:
- Explicit records containing «کوی مهمانسرا».
- Explicit records containing «خیابان مهمانسرا».
- A «۲۰ متری مهمانسرا» record only when the same address also contains «خیابان ساری» and «نبش مهمانسرا».

It does not match an address merely because it contains the word «مهمانسرا». It does not infer that unrelated alleys belong to the target area.

## Schedule and command polling

- The outage website is scanned automatically once every hour at minute 7, using the Asia/Tehran timezone.
- Bale is polled for authorized bot commands every 5 minutes, the shortest interval supported by GitHub Actions scheduled workflows.
- Sending `/check` to the Bale bot from the configured private chat runs an immediate outage scan and returns a short result.
- GitHub-hosted runners are temporary; no always-on server is required.
- GitHub scheduled runs can be delayed or, during periods of high load, potentially dropped. Therefore Bale command processing is not real-time and may take several minutes.

## Configure Bale

1. In Bale, create a bot with @botfather.
2. Open the bot and send /start.
3. Add these repository Actions secrets under Settings → Secrets and variables → Actions:
   - `BALE_BOT_TOKEN`: the bot token from BotFather.
   - `BALE_CHAT_ID`: the private chat ID allowed to issue commands and receive alerts.
4. Never put either value in source files, issues, commits, or public logs.

Only messages arriving in the configured `BALE_CHAT_ID` can trigger commands. Other chats are ignored.

## Bot commands

- `/start` or `/help`: show command help.
- `/check`: run an immediate outage scan. If no new or changed record is found, the bot sends the latest matching record currently present in the source table as a diagnostic sample; this resend does not change the deduplication state.

The bot update offset is persisted in `state/bot_updates.json` so previously processed messages are not repeatedly handled. The existing notification deduplication state remains in `state/sent.json`.

## Notification behavior

- A single Bale message is sent when one or more new or changed target-area schedule entries appear.
- Repeated unchanged entries are suppressed using `state/sent.json`.
- A removed source record is not treated as a confirmed cancellation.
- Source or parsing failures fail the workflow; they are not reported as «no outage».
- The GitHub Actions `GITHUB_TOKEN` writes the non-secret notification and bot update state to this repository. No additional GitHub personal access token is required.

## Manual test

Use Actions → Mehmansara outage monitor → Run workflow. You can also send `/check` to the Bale bot from the configured private chat.
