# LOBRC Compendium

Download `Compendium_1.3.html` from the [Compendium 1.3 release](https://github.com/aislopworks/app-releases/releases/tag/compendium-1.3) and open it in your browser. The file includes the collection and champion editor. You can browse the offline collection, create and edit champions, import drafts, and export ZIPs without a key.

The collection checks for updates from the public LOBRC roster feed when connected. The optional **Write with Claude** controls send a request to Anthropic only when you use a Claude action. Enter your own Anthropic API key in Settings to use those controls. Your browser sends the key to Anthropic with those requests, stores it locally if you choose to save it, and excludes it from ZIP exports. Anthropic API usage may incur charges.

## Release checks

Run `python3 lobrc/compendium/verify.py` from the repository root. `VERSION` names the artifact and `SHA256` contains its lowercase SHA-256 digest. The verifier checks the public files, the offline collection and the decoded champion editor for unexpected paths, credentials, embedded data and request destinations.

Verify the HTML against the tested LOBRC source before updating the public files. The source checks compare the roster and art with the game, and the browser tests cover offline authoring, import and export, roster refresh and the optional Claude controls. Keep private drafts, reference pictures, saves and credentials out of the release directory. Add a new version for updated artifact bytes.

After verification on `main`, the Compendium workflow publishes one HTML asset for the version and verifies the checksum of the downloaded asset. The roster feed has its own publisher.
