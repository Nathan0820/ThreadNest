# Moving to one server

The one-time steps for S10-03. Everything runs from the repository root with
`python3 scripts/deploy_aws.py --profile PROFILE --account-id ACCOUNT --stage …`,
shortened to `deploy` below. **Stack stages only show a preview until `--apply` is
added. Get the owner's go before each `--apply`, `final-copy` and `restore`.**

## Rehearse

The old site keeps running. The only change to it is step 9, which replaces its
database storage alarm.

1. Build the ARM image from a merged `sprint/10` commit, with its label, and test it:

   ```sh
   docker build --platform linux/arm64 -t threadnest-backend:dev \
     --label org.opencontainers.image.revision=$(git rev-parse HEAD) backend
   python3 scripts/smoke_aws_database.py --image threadnest-backend:dev
   ```

2. `deploy image`, and keep the address it prints.
3. `deploy server --image-uri ADDRESS`, read the preview, then add `--apply`. **The new
   server costs money from here**, about USD 0.80 a day.
4. `deploy bootstrap`, then `deploy move`, with `--apply` after its preview.
5. `deploy copy`. It prints the name of the dump.
6. `deploy restore --dump NAME`. It stops unless every table has the same row count and
   checksum as the copy. Write down how long steps 5 and 6 take.
7. `deploy service`, with `--apply` after its preview.
8. Check `https://ADDRESS/health/ready` with a normal HTTPS client. The certificate must
   be trusted without any exception.
9. `deploy monitoring`, with `--apply` after its preview.
10. `deploy backup`, then `deploy restore` with that backup's name. BackupMissing and
    CertificateExpiring must turn OK.
11. Release a copy of the API that always fails its health check. The update must fail,
    and ECS must go back to the working version by itself:

    ```sh
    aws ecs describe-task-definition --task-definition API_TASK_ARN --query taskDefinition |
      jq '{containerDefinitions, executionRoleArn, taskRoleArn, networkMode, runtimePlatform,
           requiresCompatibilities, family: "threadnest-demo-rollback-test"}
          | .containerDefinitions[0].healthCheck.command = ["CMD", "false"]' > /tmp/broken.json
    aws ecs register-task-definition --cli-input-json file:///tmp/broken.json
    aws cloudformation deploy --stack-name threadnest-demo-server-api \
      --template-file infra/aws/server-api.yaml --parameter-overrides ApiTaskArn=BROKEN_TASK_ARN
    ```

12. Stop the server in EC2 for ten minutes, then start it. ServerDown must email, and the
    API must come back with its data. A plain reboot is too short to set off the alarm.
13. `deploy stop` until the move, so a second copy of members' data isn't online. Then
    [drop](one-server.md#restore-a-backup) every `threadnest_until_…` database.

Test accounts only: the rehearsal shares the photo bucket with the live site, so deleting
a real post or account there would delete the live photos.

## Move

Members can read but not write or sign in from step 3 until step 7, about half an hour.

1. Prepare the pull request that switches releases to `sprint/10`
   ([steps](continuous-deployment.md#moving-releases-to-a-new-sprint-branch)) and wait
   until its checks pass. Don't merge it yet.
2. Change the GitHub environment rule to `sprint/10`, and run `configure_cd.py --apply`
   **from the pull request's branch**. The version on `sprint/10` still expects
   `sprint/9` and refuses. Check that it finished without an error. From here `sprint/9` can't release.
3. `deploy final-copy`. The old site becomes read-only, then its database is copied.
4. `deploy restore --dump NAME`. It starts the API when the data matches.
5. Check the new API directly: sign in with a test account, open an old photo, write a
   post with a photo, and delete it.
6. Merge the pull request. Its release updates the API and points the website at the
   server.
7. Repeat step 5 on the website, signing in to an existing account.
8. Stop the old database. `deploy backup` once more.

## Going back

- **Before step 6:** `deploy stop`, then `deploy reopen`. The old site accepts writes again. Undo step 2 to
  release from `sprint/9`.
- **After step 6:** anything written since the move is lost. Posts and accounts deleted
  since then come back, without their photos, so delete them again by hand. Start the old database, run
  `deploy reopen`, undo step 2 with the `sprint/9` version of `configure_cd.py`, and rerun
  the last `sprint/9` release.

AWS starts a stopped database again after seven days, and it then costs money.

## After seven good days

A separate pull request removes the old setup: the service stack (load balancer and
Fargate), the move stack, the tasks stack, and the database from the foundation, with a
final snapshot. Drop the remaining `threadnest_until_…` databases on the server too: they
hold members' data. Compare the first full week's cost with the estimate then.
