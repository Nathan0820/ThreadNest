# Sprint 9 review

Sprint 9 delivered all four items in the [sprint plan](product/sprints.md#sprint-9--photos). Members can add up to four photos to a post. The API re-encodes every photo without its camera or location data and keeps it in a private S3 bucket. Only members who may read the post get links to its photos, and each link lasts 5 minutes. Deleting the post or the account deletes the files.

| Planned outcome | Delivered behavior | Verification |
| --- | --- | --- |
| S9-01 · Photo storage and uploads | Migration 0012 adds `post_photos`. `POST /photos` takes one JPEG, PNG or WebP, applies its rotation, shrinks it to 2,048 px and stores only the new JPEG. Photos left off a post for a day are deleted at the owner’s next upload. | Tests cover wrong types, oversized files, image bombs, truncated files and a storage failure; none leave a row. |
| S9-02 · Attach and serve photos | Creating or editing a post takes `photo_ids`. Links come only from `with_counts()`, which only gets posts the viewer may read. A feed page still uses one photo query. | On PostgreSQL, ten posts claiming one photo at once give one winner. |
| S9-03 · Photo UI | The composer resizes photos in the browser and shows previews with Remove and an upload state. Posts show a grid of 1–4 photos. | The three-account browser demo passes. |
| S9-04 · AWS pieces | A private, encrypted, TLS-only bucket, and an API role that can only read, add and delete files under `posts/`. Each release checks that role before publishing. | cfn-lint and Guard pass, and 16 deliberately broken templates were rejected. Applied to the account on 22 December 2026. |

Also delivered: posts name their real audience, a new comment stays visible in a long thread, a draft gets its date when first published (migration 0013), comment names link to profiles, and photos open whole in a viewer ([#97](https://github.com/Nathan0820/ThreadNest/pull/97)).

Changes from the plan:

- **No MinIO in Compose.** It stopped publishing community images. Compose uses a local folder, and tests cover the S3 code with stubbed responses.
- **Smaller PNG and WebP limit.** They stop at 8 megapixels instead of 6,000 px a side (see below).
- **No new budget alert.** The account already has a USD 25 monthly budget that emails at USD 5, 15 and 25, and when the forecast passes 25. `infra/aws/budget.yaml` stays as an unused template.

## Hosted check

Run through the hosted site’s gateway on 22 December 2026 with two disposable accounts, an author and a reader.

1. The author uploads three photos of about 1.1 MB, in 5.8, 2.5 and 2.8 seconds. The file checked in the bucket is an encrypted JPEG.
2. The reader opens the post and gets both photos in order. The one downloaded has no camera or location data.
3. The same address without its signature returns 403, and a guest asking for the post gets 401.
4. The author goes private, and the reader gets 404 with no photo links.
5. The author deletes the post, and its files leave the bucket.
6. Deleting the author’s account removes the last photo.

Both accounts were then deleted, signing in with each failed, and the bucket was empty.

This check did not click through the pages, wait for a link to expire, move a post to drafts, or cover the changes in #97. The [browser demo](../frontend/tests/threadnest.spec.ts) covers drafts and the pages locally: run `npm run test:e2e -- -g "Sprint 9 demo"` from `frontend/`.

## Backend and release notes

The [photo upload notes](../backend/docs/photo-uploads.md) record the exercise at the hosted limit of 512 MB. In the first version, one 36-megapixel PNG or WebP, or four phone photos at once, killed the only API task. A lock was not enough, because each thread keeps its own freed memory. One encoder thread fixed it: 12 uploads of about 9 MB all saved, with a peak of 354 MB. With sign-ins running throughout, the highest peak was 458 MB.

Signed links use 12 ms of API CPU for a page of 40 photos, against 140 ms for streaming them through the API.

[The first `sprint/9` release](https://github.com/Nathan0820/ThreadNest/actions/runs/50965829376) deployed `d3748f9` on the first attempt. About seven minutes after the backend deploy, the API logs had no errors, the outage, rollback and storage alarms were clear, and API memory had peaked at 22%. The GitHub environment `threadnest` now allows only `sprint/9`.

Carried over:

- **API memory is tight.** Measure again before adding videos in Sprint 10. The hosted task has not been tested with several large uploads at once.
- **Hosting cost.** The estimate of USD 65–80 a month is well above the USD 25 budget. Check the remaining credits before Sprint 10.
- **Hosted email**, which could use the new API role after a reviewed change, plus a verified sending identity.
- **`GATEWAY_SECRET` on the hosted app**, for the per-address limits.
- **The deployment alarm counts 404s from scanners.** It did not fire this time.

Next is Sprint 10: short videos.
