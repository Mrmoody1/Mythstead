# Reporting a problem (or an idea)

Something not working? A report tells us exactly what happened on your PC, so we can fix it for you and for
everyone else in the next update. It takes about two minutes.

## 1. Make a report

<!-- linux -->
In a terminal:

```bash
mythstead report
```
<!-- /linux -->
<!-- windows -->
In **PowerShell** (Start menu › type PowerShell › Enter):

```
wsl -d Mythstead -- mythstead report
```
<!-- /windows -->

It runs the self-test, then saves **one file** with what support needs: Mythstead's version, your PC (system,
memory, disks), which apps are running, and the end of the setup and update logs.
<!-- linux -->
The file is in your home folder, called `mythstead-report-<date>.txt`.
<!-- /linux -->
<!-- windows -->
The file is put on your **Desktop**, called `mythstead-report-<date>.txt`.
<!-- /windows -->

**Nothing private is in it.** Passwords, keys, tokens, email addresses and your Tailscale network's name are
taken out before it's saved. Open it and have a look first if you like: it's plain text.

**Setup stopped before it finished?**
<!-- linux -->
- From the unzipped `mythstead-x.y.z` folder, run: `python3 tools/report.py`
- If that doesn't work either, send the file `~/.mythstead/install.log` instead.
<!-- /linux -->
<!-- windows -->
- Send the setup's own log: paste `%LOCALAPPDATA%\Mythstead\setup.log` into File Explorer's address bar to find it.
- If Mythstead's Linux was already set up, `wsl -d Mythstead -- python3 ~/mythstead-src/tools/report.py` makes the
  full report.
<!-- /windows -->

## 2. Send it

Email **{{SUPPORT_EMAIL}}** with the report attached, or message us on {{SUPPORT_URL}}.

- **Subject:** `Mythstead problem: <a few words>`, for example `Mythstead problem: films don't show on my phone`
- **In the email:**
  1. What you were doing (installing, updating, adding an app, watching a film…)
  2. What you expected to happen
  3. What happened instead. Copy any error message word for word, or add a screenshot.
  4. Whether it happens every time, or only sometimes

## Where the logs are

If you'd like to look yourself:

<!-- linux -->
| What | Where |
|------|-------|
| Setup | `~/.mythstead/install.log` |
| Updates | `~/.mythstead/update.log` |
| The last self-test | `~/.mythstead/selftest-latest.txt` |
| One app (why it stopped) | `mythstead logs <app>`, for example `mythstead logs jellyfin` |
| What's running | `mythstead status` |
<!-- /linux -->
<!-- windows -->
| What | Where |
|------|-------|
| Windows setup | `%LOCALAPPDATA%\Mythstead\setup.log` |
| Mythstead's setup | `wsl -d Mythstead -- cat ~/.mythstead/install.log` |
| Updates | `wsl -d Mythstead -- cat ~/.mythstead/update.log` |
| One app (why it stopped) | `wsl -d Mythstead -- mythstead logs <app>` |
| What's running | `wsl -d Mythstead -- mythstead status` |
<!-- /windows -->

## Never send

Your passwords, backup password, security tokens, keys or emergency kit. **Support will never ask for them.**
The report leaves them out for you.

## Ideas and requests

Something you'd like Mythstead to do, or an app you'd like added? Email {{SUPPORT_EMAIL}} with the subject
`Mythstead idea: <a few words>`. Every idea is read, and the popular ones shape the next versions.

## Testing Mythstead?

Thank you! Please send a report **even when everything worked**: run the report after setup finishes, and add
three quick answers to your email:

1. How long did setup take, roughly?
2. Was any step confusing, or did anything make you stop and wonder?
3. Anything you expected that isn't there?
