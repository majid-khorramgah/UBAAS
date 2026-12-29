# Desktop release v0.3.1 acceptance record

The provided v0.3.0 archive identifies commit
83377a549498a1c78577e6181e5982eea8b35336. Packaging only, not a new annotation
milestone. Schema head remains 18216a1e0001.

## Executed locally
- Python 3.12.16 on Debian 13 x86_64.
- 5 portable unit tests passed (platform paths, password handling, remote TLS,
  environment import, migration head).
- Source Qt offscreen smoke passed (workspace construction, video canvas, Excel).
- Source PostgreSQL 16.2 isolated acceptance passed: initial migration,
  project creation, synthetic AVI import, video navigation, canvas and Excel.
- First frozen build passed the GUI and spreadsheet operations, but in-process
  synthetic torch export was unsupported. The updated build generates the
  fixture before freezing and exercises trusted exported-program loading only.

## Further checks
The Windows and macOS native jobs are defined but were not run in this
environment. The GitHub execution logs, smoke reports, generated artifacts
and subsequent hands-on native installation/launch are required before
certification. No new full-suite result is asserted. The previously reported
Windows full suite is not evidence that these new distribution changes pass
the complete suite.

No production data, passwords, or real models are included in the deliverable.
The distribution is a preview requiring a separately configured PostgreSQL
server, weights when applicable, and a license/signing review before publication.

## Frozen local candidate follow-up

- Native PyInstaller x86_64 build succeeded; CPU smoke passed including
  trusted synthetic exported-program load through OSNet.
- Initial frozen database acceptance exposed a dynamically imported
  logging.config module. Moving that import to the CLI-only logging branch
  and updating the bundled Alembic resource resolved it. A fresh isolated
  PostgreSQL database then passed full schema initialization, project/video
  creation, frame 3 navigation, Qt, Excel and synthetic OSNet checks.
- Debian 13 candidate is a tested frozen tree packaged as a local .deb;
  it is not an Ubuntu 24.04 CI build, signed release or installation test.
  PostgreSQL reported an unrecognized local timezone alias Iran and fell
  back to UTC; future CI bundles explicitly collect tzdata and logging.config.
- The package installer was verified against a simulated Git repository made
  from the exact supplied archive (test-only commit ID in its copied
  manifest), including dry-run, installation and idempotent preflight.
- Optional TIFF Qt plugin dependency libtiff.so.5 was unavailable on Debian
  13; TIFF plugin is not certified. AVI/OpenCV and canvas smoke passed.

The additional hidden imports and dependency collection in the GitHub build
definition have not yet been executed on the three target runners.
