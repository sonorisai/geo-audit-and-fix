# 01. Connect to a WordPress site

> **Not yet tested:** the templates in this folder have not been run on a live site. Try every template and step on a test or staging site first.

Goal: safe access to the site, a password that never appears in a chat, and one read-only test that tells you which way of working will succeed on this site.

## 1. Ask the owner for access

Send something like this:

> Hi. To make the fixes from the audit, I need my own login to your website. Could you add me as a new user with the Administrator role, using my email address? WordPress will email me an invitation. Please do not send me your own password. Two more things: does your host keep backups we could restore from, and is there a time of day when the site is least busy?

Why your own account: you can be removed later in one click, and every change is recorded under your name, not the owner's.

## 2. Create an application password for your own user

An application password is a separate password that lets a script or your assistant use the site's API as you. It cannot be used to log in to the admin screens, and you can revoke it at any time without touching your normal password.

WordPress has had application passwords built in since version 5.6. They are on your user profile page:

1. Log in to the site's admin area.
2. Go to **Users**, then **Profile** (your own profile).
3. Scroll to the **Application Passwords** section.
4. Type a name you will recognise later, for example `geo-fixes`, and click the button to add it.
5. WordPress shows the password **once**. Copy it straight into step 3 below. Do not paste it anywhere else.

If the section is missing: application passwords are normally only offered on sites served over HTTPS, and some security plugins switch them off. (Not verified: which plugin is responsible on your site. Ask the owner or host.) You can still work through the admin screens in a browser, as described in guide 02.

## 3. Store it as an environment variable

An environment variable is a named value your computer keeps for programs to read. Your assistant can then use `WP_APP_PASSWORD` by name without ever seeing the value in the chat.

Run these in **your own terminal**, not in the AI chat. They ask for the password without showing it on screen or saving it in the command history.

**Windows PowerShell**

```powershell
$env:WP_SITE = "https://example.com"
$env:WP_USER = "your-wordpress-username"
$s = Read-Host "Paste the application password" -AsSecureString
$env:WP_APP_PASSWORD = [System.Net.NetworkCredential]::new("", $s).Password
```

**macOS or Linux**

```bash
export WP_SITE="https://example.com"
export WP_USER="your-wordpress-username"
read -rs -p "Paste the application password: " WP_APP_PASSWORD; echo
export WP_APP_PASSWORD
```

**Use these session-only variables by default.** They last until you close that terminal window, and the password is never written to disk. Run the commands again in each new window.

To keep the site address and username for future windows (these are not secret):

- **Windows PowerShell**, run once in the same window, then open a new one:

  ```powershell
  [Environment]::SetEnvironmentVariable("WP_SITE", $env:WP_SITE, "User")
  [Environment]::SetEnvironmentVariable("WP_USER", $env:WP_USER, "User")
  ```

- **macOS or Linux:** add the `export WP_SITE` and `export WP_USER` lines to your shell's start-up file.

> **Warning: storing the password permanently saves it in plain text.** On Windows, `[Environment]::SetEnvironmentVariable("WP_APP_PASSWORD", ..., "User")` writes it unencrypted into your user profile, where any program running as you can read it. On macOS or Linux, an `export WP_APP_PASSWORD=...` line in a start-up file does the same. Do it only on a computer that is yours alone, and revoke the application password in WordPress when the work is finished.

Tell your assistant: "The site address, username and application password are in the environment variables `WP_SITE`, `WP_USER` and `WP_APP_PASSWORD`. Never print the password."

## 4. First test: the discovery address (read-only)

Every WordPress site has an API address at `/wp-json/`. Asking it for its list of features changes nothing. This one test tells you whether your assistant can work through the API on this site.

**Windows PowerShell** (`curl.exe` comes with Windows 10 and later)

```powershell
curl.exe -sS -D - -o wp-discovery.txt "$env:WP_SITE/wp-json/"
Get-Content wp-discovery.txt -TotalCount 3
```

**macOS or Linux**

```bash
curl -sS -D - -o wp-discovery.txt "$WP_SITE/wp-json/"
head -c 300 wp-discovery.txt; echo
```

The first command prints the reply's headers (starting with a status line such as `HTTP/2 200`). The second shows the start of the reply's body.

Then the same with your login, which asks WordPress who you are. Still read-only:

```powershell
curl.exe -sS -D - -o wp-me.txt -u "$($env:WP_USER):$($env:WP_APP_PASSWORD)" "$env:WP_SITE/wp-json/wp/v2/users/me"
Get-Content wp-me.txt -TotalCount 3
```

```bash
curl -sS -D - -o wp-me.txt -u "$WP_USER:$WP_APP_PASSWORD" "$WP_SITE/wp-json/wp/v2/users/me"
head -c 300 wp-me.txt; echo
```

Delete `wp-discovery.txt` and `wp-me.txt` when you are done. They do not contain the password.

## 5. Read the result

| What you see | What it means | What to do |
|---|---|---|
| Status `200` and a body that starts with `{` and contains `"namespaces"` (discovery) or your username (the login test). | You reached WordPress itself, and the API works. | Your assistant can read through the API. Keep every write behind a snapshot and a live check (guides 02 and 03). |
| Status `401` or `403`, and a body that is JSON (starts with `{`) with an error message. | You reached WordPress, but the login was refused. | Check the username, and create a fresh application password. Make sure it is your own user. |
| Status `403` or `503`, a body of HTML with a title such as "Just a moment...", or a header named `cf-mitigated`. | A firewall answered instead of WordPress. Your request never reached the site. | See "If a firewall answers" below. Do not try to get past it. |
| Status `404`, or an HTML page from the site itself. | The API is switched off or moved, or this is not the site's real address. | Try `$WP_SITE/?rest_route=/`, which reaches the same API on sites without "pretty" web addresses. If that also fails, ask the owner or host. |

Record the result with its evidence word: "API reachable with login (measured, date)".

## If a firewall answers

Firewalls differ from site to site, and their settings change over time. A firewall that blocks API calls today may let them through after a settings change, and the reverse. A conclusion drawn from one test on one day does not hold for every site or every day.

So the rule is: **do not assume either way. Test first, on this site, today.**

If the firewall blocks you:

1. **Do not try to slip past it.** Changing the browser name or headers your request sends is not a fix, and it is not your decision to make. Spend no time on it.
2. **Work in the browser instead.** A person logged in to the admin screens normally passes the firewall's check. Guide 02 is written for that way of working.
3. **Ask the owner.** Whoever runs the firewall can allow the `/wp-json/` path for your account. Never change the site's firewall or security plugin settings yourself.
4. Keep the application password anyway. It will work the day the path is allowed.
