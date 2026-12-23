---
tags: [threadnest, map]
---
# Threadnest brain

Short, linked notes on how Threadnest works and why. Read the one note you need, then the code it names. Code paths start at the repo root. When a note and the code disagree, the code is right: fix the note.

To browse the graph, open this folder (`docs/brain`) as a vault in Obsidian. Link notes with ordinary Markdown links, not `[[…]]`, so they also work on GitHub.

## How it fits together
- [Architecture](Architecture.md): the two deployables and the path of a request
- [Data model](Data%20model.md): the 11 tables, deletion and migrations
- [Frontend](Frontend.md): pages, SWR cache and design

## Rules that protect members
- [Visibility rules](Visibility%20rules.md): who can read what. **Read this before touching any post query.**
- [Auth and sessions](Auth%20and%20sessions.md): passwords, tokens, emailed links
- [Gateway](Gateway.md): the Next.js layer between browser and API
- [Moderation and rate limits](Moderation%20and%20rate%20limits.md)

## Features
- [Feeds and pagination](Feeds%20and%20pagination.md)
- [Likes and comments](Likes%20and%20comments.md)
- [Follows and private accounts](Follows%20and%20private%20accounts.md)
- [Activity](Activity.md)
- [Photos](Photos.md)

## Working on it
- [Testing](Testing.md)
- [Deploys and AWS](Deploys%20and%20AWS.md)
- [Decisions](Decisions.md): what was chosen, what was rejected, why
- [Gotchas](Gotchas.md): things that already cost someone time
- [Roadmap](Roadmap.md)
