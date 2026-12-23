---
tags: [threadnest, backend, feature]
---
# Photos

## Post photos
Code: `backend/app/routers/photos.py`, `backend/app/storage.py`, `frontend/src/lib/photos.ts`.

1. The browser shrinks the image to 2,048 px and sends a JPEG. The [Gateway](Gateway.md) caps it at 4 MB.
2. The API re-encodes it to a JPEG with no metadata. **Never store or serve the original bytes.**
3. The photo waits without a post. Creating or editing a post claims it through `photo_ids` (4 at most, yours only, in order).
4. `with_counts()` returns a signed link that lasts 5 minutes.

- Uploads must fit the API's 512 MB: one encoder thread, four uploads in memory, one per member, and 8 MP at most for PNG and WebP. Read `backend/docs/photo-uploads.md` before raising any of them.
- On an edit, leaving out `photo_ids` keeps the photos; a list replaces them.
- Files are deleted **after** the commit. If that fails, the unclaimed row stays and the owner's next upload retries it.
- Photos nobody claims within a day are swept on the owner's next upload.
- A link already handed out works until it expires, even if the post is hidden.
- Every refetch signs new links. `photo-grid.tsx` keeps the one that loaded until it fails, so photos aren't downloaded again.

| Environment | Storage |
| --- | --- |
| Vercel | A private Blob store when `BLOB_READ_WRITE_TOKEN` is set, served through signed `/media/posts/…` links |
| AWS | S3 when `MEDIA_BUCKET` is set; the browser loads straight from S3 |
| Compose, native, tests | A folder (`MEDIA_DIR`), served through signed `/media/posts/…` links |

S3 links must be signed with SigV4 for the Singapore host. boto3 defaults to SigV2, which S3 refuses for new buckets.

The sprint plan mentions MinIO for Compose. What shipped is the local folder.

## Profile pictures
A separate, older path in `backend/app/routers/pictures.py`: exactly 256×256 JPEG, 96 KB at most, stored in PostgreSQL. Reading one is public; each replacement gets a new random `picture_id`.

Related: [Visibility rules](Visibility%20rules.md), [Deploys and AWS](Deploys%20and%20AWS.md).
