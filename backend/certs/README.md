# Public RDS trust bundle

`rds-ap-southeast-1-bundle.pem` contains public AWS RDS certificate authorities.
It is not a private key. Downloaded on 2026-12-18 from:

https://truststore.pki.rds.amazonaws.com/ap-southeast-1/ap-southeast-1-bundle.pem

SHA-256: `3c696020a3b7c6721085d182211c28024ab01873ade35dcc7eeebb89c20ee979`.

AWS tasks use this bundle with `PGSSLMODE=verify-full`. When updating trust
anchors, download from the official AWS truststore over verified HTTPS, review
the certificates and update the recorded hash. Rebuild and deploy the image.
The Git and Docker ignore rules allowlist this exact public PEM filename while
continuing to exclude other PEM and private key files.
