# app-releases

Public download host for **aislopworks** Android apps. There is no source code here.

Each app has its own folder and its own release-tag prefix:

| App | Manifest | Release tags |
|---|---|---|
| Road Rash Roguelite | [`roadrash/latest.json`](roadrash/latest.json) | `roadrash-v*` |
| Champion Forge (LOBRC) | [`championforge/latest.json`](championforge/latest.json) | none (APK in `championforge/apk/`) |

The apps check their manifest on launch and offer an update when a newer build exists.
Releases are published automatically by CI from the private app repositories. Every APK is signed with its app's private key, so a modified APK cannot install over the real app.

This repository does not accept issues or contributions.
