# Unattended Drive access, once, instead of a token paste every session

Fetching a drop needs a credential: `scripts/fetch_kmz_member.py` signs three
ranged requests to pull a few KB of `doc.kml` out of a KMZ that is hundreds of
megabytes, leaving the photographs in Drive. A `ya29.` access token does that
but lasts about an hour, so every new container needs a fresh paste.

A **refresh token** plus a client id and secret replaces the paste for good:
it mints access tokens on demand and does not expire. The files are shared with
four named people rather than by link, so an API key alone will not open them -
a key works only on public files.

## The one thing that goes wrong

Google issues a refresh token that **expires after 7 days** when the OAuth
consent screen's publishing status is **Testing**. That turns a one-off setup
into a weekly chore. Publishing the app to **In production** removes the
expiry. Because `drive.readonly` is a restricted scope, an unpublished-but-
unverified app shows a warning screen and is capped at 100 users - neither
matters here, since the only user is you. Verification is needed to remove the
warning, not to make it work.

## Steps

1. **Project and API.** console.cloud.google.com -> create or pick a project ->
   APIs & Services -> Library -> enable **Google Drive API**.

2. **Consent screen.** APIs & Services -> OAuth consent screen -> User type
   **External**. Fill in app name and your own email. Add the scope
   `https://www.googleapis.com/auth/drive.readonly` and nothing else.

3. **Client.** Credentials -> Create credentials -> OAuth client ID -> type
   **Web application**. Under *Authorised redirect URIs* add exactly:

       https://developers.google.com/oauthplayground

   Save, then copy the **client ID** and **client secret**.

4. **Publish.** Back on the OAuth consent screen, press **Publish app** and
   confirm, so the status reads *In production* rather than *Testing*. Skip
   this and the refresh token dies in 7 days.

5. **Mint the refresh token.** developers.google.com/oauthplayground ->
   gear icon, top right -> tick **Use your own OAuth credentials** -> paste the
   client ID and secret. In the left panel enter the scope
   `https://www.googleapis.com/auth/drive.readonly` -> *Authorize APIs* ->
   sign in as the account the folder is shared with -> accept the unverified-app
   warning via *Advanced* -> **Exchange authorization code for tokens**.
   Copy the **refresh token**.

6. **Store the three values** as environment variables on the cloud
   environment, named exactly:

       GOOGLE_CLIENT_ID
       GOOGLE_CLIENT_SECRET
       GOOGLE_REFRESH_TOKEN

   `fetch_kmz_member.py` prefers these over everything else and never writes
   them to disk.

## Before you do step 6

The environment variable store holds values in **plain text** and shows them in
the approval prompt. A refresh token there is a standing key to every file the
account can read in Drive, not only this folder, and it does not expire. If
that is wider than you want, two narrower options:

- **A second Google account** that the MCA folder alone is shared with. Mint the
  refresh token on that account; it can then reach nothing else.
- **A service account.** Create one, share the MCA folder with its generated
  address, and use its key. No consent screen, no expiry, and its reach is
  exactly what you share with it. The cost is a JSON key rather than three
  strings.

Either keeps a lost token from being a key to the whole of Drive.

## Check it worked

    python3 scripts/fetch_kmz_member.py 1UvNmHjPK7FeLY6ZTDxQRqvPF7q0xy743 /tmp/z10

That is the Zone 10 drop of 29 Nov 2026. A few KB should move, not 288 MB.
