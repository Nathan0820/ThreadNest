# Photo upload memory and serving

Notes from the Sprint 9 backend exercise: how many photo uploads fit in the
hosted API task, and why photos are served through signed links.

Measured on 22 December 2026 in throwaway arm64 containers on a laptop, held to
the hosted task's limits (0.25 CPU, 512 MB, no swap), with PostgreSQL 18. The
hosted task was x86 on Fargate at the time, so expect the same memory shape but other times.

## One photo

A fresh process that imports the app uses 138 MB before it touches a photo.

| Upload | Time | Peak memory |
| --- | ---: | ---: |
| 2048 × 1536 JPEG, what the browser sends | 0.2 s | 138 MB |
| 12 MP phone JPEG | 1.4 s | 215 MB |
| 16.7 MP progressive JPEG, rotated (largest that decodes at full size) | 1.7 s | 270 MB |
| 24 MP progressive JPEG, rotated (6000 × 4095) | 1.2 s | 173 MB |
| 36 MP JPEG | 1.8 s | 186 MB |
| 8 MP PNG with transparency | 0.9 s | 197 MB |
| 8 MP WebP | 1.0 s | 243 MB |
| 12 MP PNG with transparency | 1.8 s | 258 MB |
| 12 MP WebP | 1.7 s | 308 MB |
| 16.7 MP WebP | 2.7 s | 400 MB |
| 36 MP PNG, no transparency | 5.7 s | 487 MB |
| 36 MP PNG with transparency, or WebP | killed | over 512 MB |

JPEG can decode at a half or a quarter of its size, so a 36 MP one costs less
than a 12 MP one. The decoder has to be asked for a box with the photo's own
shape: asked for a square, it kept 6000 × 4000 at full size (359 MB for one
upload in the PR review). PNG and WebP always decode in full. The first version accepted
6,000 px a side for all three, so **one** direct upload could kill the only API
task. A PNG like that can be 0.1 MB, so the 10 MB limit didn't help.

## Several at once

| Version | Uploads at once | Result |
| --- | --- | --- |
| No limit (first version) | 4 × 12 MP JPEG | API killed |
| One at a time with a lock | 8 × 12 MP JPEG | 4 saved, then API killed |
| **One encoder thread (shipped)** | 8 × 12 MP JPEG, then 12 × 12 MP WebP | all saved, peak 352 MB |
| **One encoder thread (shipped)** | 12 × 9 MB JPEG | all saved in 20 s, peak 354 MB |

The lock wasn't enough, because each request runs on its own worker thread and
glibc gives each thread its own heap, which keeps freed image memory. Four
uploads left four large heaps. With one thread there is one heap, and it is
reused. `MALLOC_ARENA_MAX=1` and a fixed `MALLOC_MMAP_THRESHOLD_` worked equally
well, but they live in the task definition, where they are easier to lose.

The two shipped rows were measured with 12 MP WebP allowed, before the cap below
was lowered.

## Uploads during sign-ins

Each Argon2 password hash takes about 64 MB, and the API allows two at once. This
is the worst case the limits must survive: 12 uploads from four members, with two
hashes running the whole time, in one process with the S3 client loaded (1 CPU,
512 MB).

| Upload | Peak memory |
| --- | ---: |
| 8 MP PNG with transparency | 361 MB |
| 24 MP JPEG | 374 MB |
| 12 MP JPEG | 389 MB |
| 8 MP WebP | 431 MB |
| 16.7 MP JPEG | 458 MB |

At 12 MP, WebP was killed in the same kind of test, so the cap is 8. These runs
call the encoder and the hashing directly, with files up to about 2 MB. Four
bodies near the 10 MB limit would add roughly 30 MB more, so little is left:
measure again before adding anything that uses memory.

## Limits that follow

- PNG and WebP: at most 8 megapixels. JPEG keeps 6,000 px a side.
- One photo is re-encoded at a time (`ENCODER`). At 0.25 CPU a second one would
  only make both slower.
- At most four uploads are in memory at once (`UPLOADS`). Later ones wait before
  their body is read, and a body that takes over 30 seconds gets `408`.
- A member holds one of those four slots at a time (`MEMBERS`), and an upload
  counts towards the 30 an hour before its body is read. So one account sending
  slow requests can't block everyone else. Four accounts together still could,
  until their hourly limits run out.

The gateway gives up after 10 seconds. Browser-sized photos take about 0.2 s
each, so a queue that long needs dozens of members posting at the same moment.
These limits are per process: they hold while the API runs one worker per task.

## Signed links or streaming

One Home page of 20 posts with 40 photos of 0.55 MB, median after a warm-up:

| | Signed links | Streamed through the API |
| --- | ---: | ---: |
| Time until the API's part is done | 20 ms | 550 ms |
| API CPU per page | 12 ms | 140 ms |
| Bytes through the task per page | 22 KB | 22 MB |

The link time excludes S3's own download time, which wasn't measured. Signing is
local arithmetic and makes no call to S3. Streaming would use about 12 times the
CPU and 1,000 times the traffic of a task with a quarter of a CPU, so photos,
and the videos in Sprint 11, go straight from S3 to the browser.
