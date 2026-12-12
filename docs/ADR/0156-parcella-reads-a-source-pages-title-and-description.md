# Parcella reads a source page's title and description

**Context:** issue #500. ADR 0125 said Parcella never fetches
bookmarked pages: a server that loads URLs on request is an SSRF tool,
and summarizing pages is the external AI's job. In practice a bookmark
saved by hand got only the title someone typed, and an empty text, so
the notes search had little to find. kermie wants a new bookmark's page
title and description in the note, where the search covers them.

**Decision:** this reverses ADR 0125's "never fetches" for one narrow
case. When a source URL is entered on the note form, the form asks
`POST /notes/page-metadata` for the page's title and description and
puts them into an empty title and an empty text. Fields that already
have content are never touched. The values land in the form, not in
the database: the user sees them, can change them, and saves as usual,
so they're found by the same search as any other note text.

What is read: `og:title`, then `<title>`, then `twitter:title`;
`og:description`, then `<meta name="description">`, then
`twitter:description`. Nothing else from the page -- no body text, no
summary (still the AI's job, ADR 0125), no images.

SSRF protection, all in `app/page_metadata.py`:

- http/https on the default ports (80/443) only.
- Every address the host name resolves to must be public
  (`is_global`, IPv4-mapped IPv6 unwrapped, no multicast). One private
  answer refuses the whole host.
- The request goes to the checked IP address (pinned), with the real
  host in the `Host` header and in TLS SNI, so certificates are still
  verified against the host name. A second DNS answer (rebinding) can't
  swap in an internal address between the check and the connection.
- Redirects are followed by hand, at most 3, each hop checked the same
  way.
- 5-second timeout, at most 512 KiB read, `text/html` only, no proxy
  from the environment.
- The endpoint needs write access to notes and is a POST, so the CSRF
  check applies: another site can't make a logged-in user's browser
  trigger fetches.

**Rejected:**

- *A bookmarklet that sends the title from the browser.* No server
  fetch at all, but it only works from the page itself, not when a URL
  is pasted into the form, which is how kermie adds bookmarks.
- *Fetching on save and storing the result silently.* The user
  wouldn't see what got written, and a slow page would slow the save.
- *Doing the same for the REST API, the MCP tools and the bookmark
  import.* API clients and the AI send their own title and text; the
  import already has the browser's title and description. Not needed
  now.

**Consequences:** Parcella now makes outbound requests to addresses a
user with write access to notes chooses -- limited to public addresses,
default ports, and a small read. Pages that need JavaScript, block
bots or sit behind a login give an empty result; the form stays as it
was. The request identifies itself as `User-Agent: Parcella`.
