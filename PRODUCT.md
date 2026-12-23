# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

The primary users are a small pilot group of 5–10 testers who already know one another. Each one writes and reads short posts on their phone or laptop, often in passing moments ("jot down a few lines on the bus", pick it up on a laptop later). Their job is to share an everyday thought, see what someone else is thinking, and come back to it later.

Design work puts these pilot members first. Threadnest is also how the developer learns to design, test and operate a relational backend, but that goal shapes scope and sequencing, not the interface.

Signed-out visitors are a secondary audience. They decide whether to join from the landing page, which gives a product tour and a local writing preview.

## Product Purpose

Threadnest is a members-only app for short posts. The pilot asks: can a small group start a conversation, respond to someone else and come back to it later? The first milestone is a working exchange between two people. The next is finding that exchange again without scrolling through everything.

Success is measured against the PRD's seven-day pilot targets (`docs/product/PRD.md`): people get started without coaching, find an author again, have conversations, return on two separate days, and correctly predict who can see their drafts, posts and comments.

## Positioning

A quieter, smaller place than public social networks. Posts are members-only, drafts are private until you choose to share, and you can always edit, unpublish or delete your own words. There is no ranking, no public web audience and no engagement chasing. People should always be able to tell who can see what they write.

## Operating Context

- Used in short sessions on mobile and desktop browsers, in light or dark mode (Light, Dark or System, remembered per browser).
- Writing starts as a private draft and is published to the members' feed when ready. A published post can be moved back to drafts.
- Reading is newest first. A shared link still requires sign-in.
- Pilot topics are harmless and public-facing, such as "What did you build this week?"

## Capabilities and Constraints

- **Built:** register, sign in and out, account details, password-confirmed account deletion, optional public profile picture (256×256 JPEG), members-only feed, post detail, author-only edit and delete, private drafts, publish and unpublish, paginated feeds (20 per page, Load more, retry, end of list) with owner totals, composer audience labels and validation (title ≤120, body ≤2,000 characters, counted the same way as the API), a dark mode switch that follows the device until flipped, responsive desktop and mobile navigation, loading, empty and error states. Likes and one level of comments (Sprint 3). Read-only member profiles, follow and unfollow with both lists, and a Following feed beside Home (Sprint 4). A private Activity page of new followers, likes and comments with an unread badge (Sprint 5).
- **Next (Sprint 6):** rate limits on sign-in and writes, and an operator who can hide posts, with an audit log.
- **Planned:** a hosting decision, then email verification and recovery (Sprint 7), private accounts (Sprint 8), photos (Sprint 9), the pilot (Sprint 11) and short videos (Sprint 12).
- **Out of scope for the pilot:** direct messages, nested comments, private accounts, follow requests, ranked recommendations, native apps, payments, public launch.
- **Technical:** Next.js App Router gateway plus a FastAPI monolith with PostgreSQL. All authorization lives in FastAPI. A draft is invisible to everyone but its author (others get a 404). Email addresses never appear on posts.
- **Terminology:** "post", "draft", "Your posts", "Drafts", "Home", "members", "Only you", "Members".
- **Undecided:** what happens to other people's comments and likes when a post is unpublished or deleted; whether follower counts are public; the moderation contact, hosting budget and pilot end date.

## Brand Commitments

- **Name:** Threadnest, a lowercase wordmark with a trailing period ("threadnest.").
- **Fixed lines:** "Little thoughts. Big connections." and "Less noise. More conversation."
- **Voice:** short, warm, friendly sentences. Curly apostrophes (’) in all user-facing copy. Errors say what happened and how to recover, kindly ("A little interruption.").

## Evidence on Hand

- Product requirements and the sprint plan: `docs/product/PRD.md`, `docs/product/sprints.md`.
- Sprint 1 release audit: `infra/aws/sprint-1-audit.md`.
- No testimonials, user quotes, metrics or press exist yet. The pilot has not recruited testers. Don't invent any.

## Product Principles

1. **Visibility is never a surprise.** Every surface makes clear who can read something: Only you, Members.
2. **Your words stay yours.** Authors can always edit, unpublish or delete, and the app confirms before anything is destroyed.
3. **Small and calm over busy.** Favor a quiet reading pace and a real exchange between people over metrics, ranking or volume.
4. **Recover gracefully.** Failures keep what's already loaded or typed and offer a clear retry.

## Accessibility & Inclusion

WCAG 2.2 AA. Every action works from the keyboard and has visible focus. Motion respects `prefers-reduced-motion`. Both Light and Dark modes must meet contrast requirements.
