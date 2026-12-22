---
tags: [threadnest, map]
---
# Threadnest brain

Short, linked notes on how Threadnest works and why. Read the one note you need, then the code it names. Code paths start at the repo root. When a note and the code disagree, the code is right: fix the note.

To browse the graph, open this folder (`docs/brain`) as a vault in Obsidian.

## How it fits together
- [[Architecture]]: the two deployables and the path of a request
- [[Data model]]: the 11 tables, deletion and migrations
- [[Frontend]]: pages, SWR cache and design

## Rules that protect members
- [[Visibility rules]]: who can read what. **Read this before touching any post query.**
- [[Auth and sessions]]: passwords, tokens, emailed links
- [[Gateway]]: the Next.js layer between browser and API
- [[Moderation and rate limits]]

## Features
- [[Feeds and pagination]]
- [[Likes and comments]]
- [[Follows and private accounts]]
- [[Activity]]
- [[Photos]]

## Working on it
- [[Testing]]
- [[Deploys and AWS]]
- [[Decisions]]: what was chosen, what was rejected, why
- [[Gotchas]]: things that already cost someone time
- [[Roadmap]]
