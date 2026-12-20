# Threadnest app design: The Reading Desk

This folder is the approved look for every **signed-in app screen and the sign-in pages**, today and for the features planned through Sprint 7. Build frontend work to match it. The landing page (`components/landing.tsx`) is out of scope and keeps its own design.

| File | What it is |
| --- | --- |
| `screens/*.png` | One image per screen, numbered as in the table below. Open these first: they are the reference. |
| `threadnest-app-design.pdf` | The same screens with notes, for people to review. |
| This file | The rules in words, for agents that cannot see images. |

The editable source is the design canvas artifact `0db3308a-1fc2-41c0-92f5-fae6db44dc0e` (owner only). If the canvas changes, regenerate the PNGs and PDF from it.

**Precedence.** Where this folder and the app-surface sections of `DESIGN.md` disagree, this folder wins. `DESIGN.md` still describes the app as graphite on paper, but the app already ships the lake-tinted tokens below. The landing-page sections of `DESIGN.md` still apply to the landing page.

## Tokens

Use the CSS variables in `frontend/src/app/globals.css`, never raw hex, so dark mode keeps working. The mockups are in light mode.

| Role | Variable | Light |
| --- | --- | --- |
| Page background | `--background` | `#f4f8f7` |
| Text | `--foreground` | `#132f2c` |
| Cards, dialogs | `--card` | `#fff` |
| Primary buttons, New post | `--primary` | `#163d39` |
| Links, unread dots, accents | `--accent-ink` | `#287269` |
| Hairlines, card borders | `--border` | `#e0eae7` |
| Chips, segmented-tab track | `--secondary` | `#ebf2f0` |
| Notices, unread rows, quotes | `--subtle` | `#f3f8f6` |
| Active nav item, own avatar | `--selected` | `#dff0ee` |
| Post body | `--body-text` | `#334744` |
| Secondary text | `--soft-text` | `#4b5f5b` |
| Timestamps, counts | `--muted-foreground` | `#5b6e6a` |
| Field borders | `--input` | `#8a9b97` |
| Liked heart | `--like` | `#d92d4b` |
| Destructive | `--destructive` | `#a62525` |

**Type.** Manrope for everything people read and tap. Georgia 500 (`--font-display`) for page titles: 40px on desktop, 32px on phones, with -0.04em tracking. The post page title is 36–38px. Post titles in lists are Manrope 17px/750; post bodies are 15px with 1.8 line height (17px with 1.85 on the post page). No text is smaller than 11px.

**Shape.** Cards have a 20px radius, side panels 16px, nav items and fields 12px. Buttons and segmented tabs are 40px pills. Borders are always 1px `--border`. Only things that float get a shadow: dialogs, toasts and the selected tab pill.

**Icons.** Lucide, 1.8 stroke, 16–20px. Pair a lock with "Only you" and a people icon with "Members".

**Touch.** Every target is at least 24px, and at least 44px on phones.

## Layout

- **Desktop:** a 216px left rail, a centre column (max 680px, 760px on profiles) and a contextual right column (260–300px), with 36px gaps and a 1240px max width.
- **Left rail:** brand, then Home, Activity (from Sprint 5, with an unread pill), Your posts (count), Drafts (count), Account, then the New post button with an `N` key hint, then the signed-in user. The active item uses `--selected` at weight 750.
- **Page header:** Georgia title, then one line with an icon saying who can see the page ("Newest first. Only signed-in members can read this feed.", "Only you can see this.").
- **Right column:** contextual help only, such as your drafts, today's prompt, "About this post" or "What shows up here". Never a welcome card repeated on every page.
- **Phone (≤640px):** a top bar with the brand and avatar, then a bottom tab bar: Home, Activity (Drafts until Sprint 5), a raised New post button, Posts and Account. Labels at 11px, a 78px bar.

## Patterns

- **Say visibility once per surface, in words.** Do it in the feed header, the composer choice or the post panel, not as a tag on every post.
- **Lists** are one white card with hairline rows. Day dividers (Today, Yesterday) separate days. Load 20 at a time, then Show more. The end says "You’re all caught up".
- **Segmented pill tabs with counts** for sibling views: Published / Drafts, Everyone / Following, Followers / Following, Open / Resolved.
- **Post row:** avatar, name (links to the profile from Sprint 4), time, title, body, then an action row with like (count, `aria-pressed`), comments (count, from Sprint 3) and copy link. The owner menu `...` sits top right.
- **Composer:** "Who can read it" is a visible two-option choice, Only you or Members. The main button follows it (Save draft or Post). Counters sit under each field (`0 / 120`, `0 / 2,000`).
- **Destructive and reversible actions:** use an Undo toast for reversible actions, such as moving a post to drafts. Use an alert dialog for permanent ones. Say what happens to other people’s likes and comments before it happens.
- **Empty states:** a short Georgia heading, one plain sentence, and one primary action that leads somewhere useful.
- **Copy:** short, friendly sentences with curly apostrophes (’). Name the action on buttons ("Delete post", not "OK").

## Screens

| # | Screen | Route | Sprint | What matters |
| --- | --- | --- | --- | --- |
| 01 | Home | `/` | shipped | Visibility line in the header, a one-row composer prompt, day dividers, a right column with drafts and today’s prompt. |
| 02 | Post | `/post/[id]` | shipped | A reading layout, one action bar, and an "About this post" panel (who can read it, who can edit it, shared links still need sign-in). |
| 03 | Your posts and drafts | `/mine`, `/drafts` | shipped | One page with counted Published / Drafts tabs. Drafts get Continue writing and Publish. |
| 04 | Account | `/account` | shipped | Profile card plus settings. Appearance is Light / Dark / Match device. An outlined "Leave Threadnest" section. |
| 05 | Sign in | `/login`, `/register` | shipped | The lakeside picture beside one form column. |
| 06 | Composer | dialog | shipped | The Only you / Members choice, counters, and the "Picking up where you left off." note. |
| 07–08 | Phone Home, phone Drafts | `/`, `/drafts` | shipped | A one-row composer, a labelled tab bar, and full-width draft actions. |
| 09 | Post with comments | `/post/[id]` | 3 | Comments in their own card, oldest first, a 1,000-character counter, Edit and Delete on your own comments. |
| 10 | Closed comments (phone) | `/post/[id]` | 3 | Author view: a notice that comments stay readable, and a Reopen button. |
| 11 | Likes and comments when a post changes | toast, dialogs | 3 | The drafts toast warns about likes and comments. Confirmations for deleting a post or a comment. |
| 12 | Following feed | `/` tab | 4 | An Everyone / Following tab on Home, plus a "You follow N people" panel. |
| 13 | Empty Following (phone) | `/` tab | 4 | An empty state that links back to Home. |
| 14 | Profile | proposed `/people/[username]` | 4 | Counts, Follow / Follow back, published posts only. Never email or drafts. Mute and report are in `...`. |
| 15 | Followers and following | proposed `/people/[username]/followers` | 4 | Counted tabs. Each row has Follow / Follow back / Following, and none for yourself. |
| 16 | Activity | proposed `/activity` | 5 | New / Earlier sections, unread tint and dot, Mark all as read, inline Follow back. |
| 17 | Report and mute | dialog | 6 | Reason radio rows, an optional note, "Also mute" with its explanation. |
| 18 | Reports (operators) | proposed `/reports` | 6 | Operators-only badge, Open / Resolved tabs, Hide it or Keep it up. |
| 19 | Recover your account | proposed `/forgot-password`, `/reset-password` | 7 | Three steps, a resend countdown, the 12-character minimum, the Verify email banner and the rate-limit alert. |

Routes marked "proposed" are suggestions; the sprint’s PR decides them. The product rules behind each screen are in `docs/product/PRD.md` (P1–P10).
