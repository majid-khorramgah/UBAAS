# UBAAS v0.3.1 — native desktop packaging preview

This release builds the Phase 18.21.6 Hotfix 2 research workspace (source
baseline `83377a549498a1c78577e6181e5982eea8b35336`) and adds a graphical
PostgreSQL connection/storage bootstrap. It is not a new scientific validation
of the algorithms and does not implement Phase 18.22 or later. The source
distribution and all existing CLI modules, tests and service APIs remain.

## Target platforms and artifacts

| Target | Runner | Artifacts |
| --- | --- | --- |
| Windows 10/11 x64 | windows-2022 | setup.exe and portable ZIP |
| Ubuntu 24.04 x64 | ubuntu-24.04 | .deb and executable tar.gz |
| macOS 14+ Apple Silicon | macos-14 | .dmg containing UBAAS.app |

Each target includes CPU PyTorch for the existing local OSNet exported-program
comparison dialog, Qt, OpenCV, core SQLAlchemy/PostgreSQL/Alembic and spreadsheet
dependencies. No CUDA runtime, weights, CVAT, PostgreSQL service, Python
installation, remote AI service, project data, or development .env is bundled.
The existing source CLI remains the way to run YOLO, pose, training, MLflow and
other experimental backend functions that have not yet been integrated into the
research desktop. Assisted/Automatic mode selection is not a claim that all
model operations have a GUI. Intel Mac, Windows ARM, Linux ARM, AppImage, mobile
apps, signing and notarization are not certified targets of this preview.

The Windows and macOS binaries are unsigned (macOS may be ad-hoc signed by
PyInstaller). OS security warnings or Gatekeeper rejection can occur. Obtain
publisher signing/notarization before general distribution; do not disable
system protections. Review project and third-party redistribution rights before
publishing binaries. The source archive has no explicit root project license.
Dependency metadata/licenses are included, but are not a complete legal audit.

## Install and start (researcher)

- Windows: run setup.exe; choose the per-user installation. Alternatively
  extract the entire portable ZIP and run UBAAS.exe from its UBAAS directory.
- Ubuntu: install the .deb with the graphical package installer or
  `sudo apt install ./UBAAS-0.3.1-linux-x86_64.deb`; launch UBAAS from the
  applications menu. The portable tar.gz must be fully extracted, then run
  UBAAS/UBAAS. The .deb describes native runtime dependencies. The Linux
  binary requires a compatible glibc and is not portable to older distributions.
- Apple Silicon macOS: open the DMG and drag UBAAS.app into Applications.
  This is a preview; public distribution requires proper signing/notarization.
- On every platform a reachable **PostgreSQL 16** instance and separate login
  and database are prerequisites. Install PostgreSQL using its operating-system
  installer/managed service or ask an administrator to provision an owned
  database. The application does not start a server or create superusers.
  Source developers may reuse their existing UBAAS PostgreSQL container.

Start UBAAS and enter host, port, database name, user and password. Choose a
writable data directory outside the program installation. For remote servers
use certificate-verified TLS (`verify-full`); an administrator must configure
trusted certificates. An existing source user may use **Import existing .env**
and select the real project file (do not upload it). Review the storage
directory for the existing video catalogue. Click **Test connection**, then
**Open workspace**. For an empty public schema only, the application asks
permission to apply all bundled migrations up to `18216a1e0001`. An unknown or
older nonempty schema is refused; back up and migrate with the matching source
version under administrator control. No research records are dropped, reset
or automatically upgraded. An existing catalogue stores media paths; moving
a database between machines requires separately copying storage and verifying
or relinking the original media, not simply changing the folder field.

Connection details are not persisted by default. If desired, explicitly select
Remember (local plaintext password, not a credential vault). The local settings
file is `connection.json` in the following per-user locations:
- Windows: %LOCALAPPDATA%/UBAAS
- Linux: $XDG_DATA_HOME/UBAAS or ~/.local/share/UBAAS
- macOS: ~/Library/Application Support/UBAAS

Corporate or shared computers should leave Remember unchecked. Uninstalling the
Windows/Linux application does not delete database contents or research storage.
Back up both before upgrading. Keep weights separately; use only trusted models.

## Maintainer: build from a Git tag

Use a fresh Python 3.12 virtual environment on each target (not the existing
full ML-development environment). Install the desktop build requirements:
```sh
python -m pip install -r packaging/requirements-desktop.txt
# Windows/Linux:
python -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu
# Apple Silicon macOS, instead of the previous torch command:
python -m pip install torch==2.6.0
python -m pip check
python -m unittest discover -s tests -p test_desktop_release_pure.py -v
```
On Windows install Inno Setup 6; run (PowerShell):
```powershell
python packaging/build_desktop.py --output E:\UBAAS_Build_Windows --iscc "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" --tag v0.3.1
```
On Ubuntu install the native Qt libraries listed in the workflow, and on macOS
use a native Apple Silicon machine with hdiutil. On either:
```sh
python packaging/build_desktop.py --output ../UBAAS_Build --tag v0.3.1
```
Choose an empty output directory. The script runs PyInstaller, a bounded
frozen offscreen smoke test (Qt workspace, canvas, Excel roundtrip, synthetic
CPU torch exported-program load via OSNet adapter (fixture generated during build)), then creates platform packages and
SHA-256 manifests. The `--database-smoke` option requires the same environment
isolation contract as the source tests and a fresh dedicated empty PostgreSQL
database; it migrates and imports a synthetic video. This option is enabled on
the Linux CI job. No tests use a production database. Manual native GUI,
installer/launch, codecs, real model and scientific workflow testing is still
required on all three platforms. Pinned direct dependencies are not a
fully locked, reproducible cross-platform dependency graph; build metadata
records installed versions.

## GitHub Actions delivery

1. Install the packaging update against the exact v0.3.0 source baseline.
2. Commit source changes to main, push main, create a **new** annotated tag
   v0.3.1, and push only that tag. Never move or overwrite v0.3.0.
3. In Actions select "Desktop release (Windows, Linux, macOS)". Three native
   jobs run independently. On a tag push, only when all three jobs pass,
   checksums are verified and a **draft prerelease** is created. If repository
   permissions prevent this, download the build artifacts and attach the
   verified files manually. A pre-existing release is never overwritten.
4. To retry without another tag use Run workflow, specify the same existing
   tag and choose whether to create a draft. If a release already exists,
   leave Create draft unchecked; download the artifacts.
5. On Releases open the draft, test the native installers on actual target
   machines, verify SHA-256, review upstream licenses and then explicitly
   Publish release only if satisfactory. Leave marked as prerelease until
   acceptance is complete.

The workflow cannot create actual Windows or macOS installers on a Linux host.
Its runner logs and smoke JSON files are the evidence for successful builds.
Do not treat a green source suite alone as proof of packaged binary quality.
