# Allen Academy Rams Schedule

Every hour this reads the public schedule at
https://allenacademy.teamsnapsites.com/schedule/ and publishes:

- a mobile-friendly schedule page to share with a small group
- `calendar.ics`, a subscribable calendar of every game
- `feeds/<team>.ics`, one subscribable calendar per team

Everything runs free on GitHub (Actions for the hourly job, Pages for hosting).

## One-time setup (about 10 minutes)

1. Create a free GitHub account if you don't have one, then create a new
   **public** repository (for example `rams-schedule`). Pages on a free account
   requires public; the data is already public on the school site.
2. Upload every file and folder from this package to the repository
   (Add file > Upload files, then drag the folder contents in, including the
   `.github` folder).
3. In the repository go to **Settings > Pages** and set **Source** to
   **GitHub Actions**.
4. Go to **Actions**, open **Update schedule**, and click **Run workflow**.
   When it turns green (2 to 3 minutes), your page is live.

## Your links

- Page: https://bdavisallen.github.io/Schedule/rams-1f7917c5f7/
- All games calendar: https://bdavisallen.github.io/Schedule/rams-1f7917c5f7/calendar.ics

Share only the page link. Everyone can subscribe from the "Add to my calendar"
button, either to every game or to the team they pick.

## Good to know

- **Refresh timing.** GitHub runs the job hourly, sometimes 10 to 20 minutes
  late at busy times. For an instant refresh, use **Run workflow**.
- **Google Calendar** checks subscribed calendars on its own schedule
  (often several hours apart). Apple Calendar and Outlook follow the feed's
  hourly hint more closely. The page itself is always current.
- **Games with no time set** in TeamSnap (shown there as TBD or 12:00 AM)
  appear as all-day "Time TBA" events and fill in automatically once a time is entered.
- **Past games stay on calendars.** The TeamSnap page drops games once they
  pass, so the job keeps its own history in `docs/.../events.json`.
- **Cancelled or removed future games** disappear from calendars on the next refresh.
- **Facility rentals** (anything containing "Rental") are left out. Edit
  `exclude_if_contains` in `config.json` to change this.
- **Game lengths** default to 2 hours, longer for golf, track, tennis and
  tournaments. Adjust in `config.json`.
- **If TeamSnap changes its page layout**, the job fails safely: the old
  calendar stays up, and GitHub emails you about the failed run.
- **Privacy.** The page is hidden from search engines and lives at an unlisted
  address, but anyone with the link can see it. Change `private_folder` in
  `config.json` to issue a new address (old subscriptions would then stop updating).
