# LinkPods

[简体中文](README.md) | English

**LinkPods** is an Android companion for AirPods, with a focus on Samsung Galaxy devices and One UI. It uses AACP for earbud controls and can request audio handoff between devices.

> **Current Status**: This unreleased build is **v2.0 / build218 (`lp.pods`)**. See the [v2.0 Release Notes](docs/release/v2.0.md) and [GitHub Releases](https://github.com/NortonLi0202/LinkPods/releases/tag/v2.0). Git tracks source and required build resources only; legacy experimental history, APKs, private keys, and device logs are excluded. Standalone earbud control (`CONTROL_ONLY`), routing side-effect isolation, bidirectional smart routing with multi-device peer switching, the Halo UI with native 3D showcase, Samsung OHO+ shortcuts & widget, ear detection, and optional foreground BLE battery estimation are implemented in source and covered by host tests; physical-device validation of actual earbud audio, multi-device stability, call recovery, and per-model/firmware coverage (starting with the `SM-X810` baseline) still has open items tracked in [Known Issues](docs/issues/README.md).

## First use

Pair AirPods in Android Bluetooth settings and check that audio plays through the earbuds. Follow the two-step onboarding in LinkPods to grant Nearby devices access and select your AirPods (Apple AAP SDP UUID matching is preferred so renamed AirPods are still recognized). No prior Root setup is required. Enable notification access for playback monitoring if you want automatic handoff.

Bluetooth audio, AACP control and cross-device handoff require separate checks. A failed handshake alone does not establish a need for Root; diagnostics and developer controls live under **Settings → About → Developer Options**. See the [rootless onboarding & coexistence notes (Chinese)](docs/design/rootless-airpods.md) for architecture boundaries and future proposals.

## Features

- **Halo Consumer UI & Native 3D Showcase**: Four-screen layout (Home → Earbud Settings / Settings → Developer Options) adapting between tablet split-pane/side-sheet and phone single-column views, with light/dark themes, listening-mode Aura glow, interactive OpenGL ES 2.0 3D earbuds/case showcase, circular battery rings, draggable noise-control capsules, and a built-in user guide. Protocol diagnostics, bridge preparation, experimental features, and logs stay consolidated under Developer Options.
- **Decoupled Control & Multi-Device Handoff**: `CONTROL_ONLY` and `AUTO_HANDOFF` share a single AACP session. Supports automatic peer switching across multiple connected devices based on the earbud connection list and active audio source, a per-earbud *Keep Local* toggle, expanded notification quick actions, optional ear-detection auto pause/resume (60s window), and an optional Smart Router mode in Developer Options. It connects on playback and releases after an adjustable idle interval even when AACP is ready. Keep Local suppresses idle release. A successful manual release request clears the lock. While locked, a pause coinciding with a source switch can trigger one resume attempt and a route request to the verified new source, with up to two retries and one media reconnect on SM-X810 / API 36.
- **Samsung One Hand Operation+ Shortcuts & Pop-up Widget**: Built-in Android shortcuts, custom shortcut picker, and an AppWidget tailored for One UI Home Screen and One Hand Operation+ pop-ups to inspect battery and trigger noise control, handoff, or yield without leaving the current app.
- **Direct-First Connection & On-Demand Bridging**: Connects directly first (with staged failure diagnostics, limited first-round I/O retry, 800 ms auto-connect backoff, and `BluetoothSocket` L2CAP fallback) without checking or requesting Root when direct access works. Exact-matched system adapters and existing Root reuse are only engaged on explicit compatibility gaps or manual bridge preparation; temporary Root always requires separate user confirmation.
- **AACP Protocol Identification & Truthful Telemetry**: Identifies supported AirPods generations from the dedicated AACP `INFORMATION` model field and gates controls by each model's capability table, with automatic `0x34` off-mode unlock and an opt-in foreground BLE battery fallback (10% step estimates, off by default). Unknown models (including AirPods Max) retain generic report-driven controls, and battery/setting states strictly distinguish live values, pending confirmation, estimates, and unavailable items.

## Requirements

- **Platform**: Android 12L (API 32)+, ARM64
- **Compatibility** — The registry contains a historical exact match and an experimental profile for SM-X810. Neither establishes support for all firmware versions. See [Adapters](docs/adapters.md).

## Build & Checks

Source verification and host tests require no connected device:

```powershell
python tools/project.py check
python tools/project.py test
```

On macOS, `python tools/project.py build-app` compiles Java, DEX, and resources into an unsigned app-only APK for build verification (no native bridge or release signing; see [CONTRIBUTING.md](CONTRIBUTING.md)).

Building a full signed release APK on Windows additionally requires Android SDK/NDK/JDK, pinned local binary dependencies, and your own signing configuration (neither committed nor implicitly downloaded). See [CONTRIBUTING.md](CONTRIBUTING.md) for full steps:

```powershell
python tools/project.py check --with-local-inputs
& .\apps\android\build.ps1
```

## Repository Layout

| Path | Contents |
| --- | --- |
| `apps/android` | Primary Android application, native UI, resources, and tests |
| `native/bluetooth` | Native bridge templates, adapter definitions, and host tests |
| `compatibility` | Exact device/build matching rules and offline capability classification |
| `third_party/sources` | Third-party sources, patches, and pinned origins required for builds |
| `third_party/payloads` | SHA-256 manifests for local binary inputs (binaries are not tracked) |
| `tools` | Project verification, release snapshot, and build-input tooling |
| `docs` | Release notes, design plans, model boundaries, and known issues |

## Documentation

- [v2.0 Release Notes](docs/release/v2.0.md) — Halo UI & 3D showcase, multi-device peer switching, Samsung OHO+ shortcuts/widget, and rootless improvements
- [v1.2 Release Notes](docs/release/v1.2.md) — Historical prerelease notes
- [Known Issues & Acceptance Matrix](docs/issues/README.md) — Open items and the `SM-X810` test matrix
- [AirPods Models](docs/airpods-models.md) — AACP model registry and capability gating rules
- [Architecture & Adapters](docs/adapters.md) — Direct-first connection decisions and adapter matching
- [Contributing & Build Guide](CONTRIBUTING.md) — Local dependencies, signing, and workflow

## License & Third-Party Notices

See [apps/android/LICENSE](apps/android/LICENSE) for application licensing and [THIRD_PARTY.md](THIRD_PARTY.md) for third-party component origins and distribution review scope.
