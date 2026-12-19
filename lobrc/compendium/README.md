# LOBRC Compendium

Download `Compendium_1.5.html` from the [Compendium 1.5 release](https://github.com/aislopworks/app-releases/releases/tag/compendium-1.5) and open it in your browser. The file includes the collection and champion editor. You can browse the offline collection, create and edit champions, import drafts, and export ZIPs without a key.

The collection checks for updates from the public LOBRC roster feed. Optionally add your own keys in **Settings**. Use **Claude** to develop a champion or polish existing spells. Apply the changes you want. Choose **Artwork** to generate one image with **Gemini**, inspect the preview and select **Use image** to add it to your ZIP. To revise one picture, enter a correction and choose **Redo image**. Check the high-resolution interface sheet against the layout guide before using the crops.

Each writing or image request may cost credits. Review what will be sent before generating. Anthropic receives your writing request. Google receives your image brief and the pictures indicated in the preview. Your browser can remember each key locally on a trusted device or keep it for one tab. Keep ZIPs private. They can contain your uploaded references. Settings keys stay out of exports.

## Release checks

Run `python3 lobrc/compendium/verify.py` from the repository root. `VERSION` names the artifact and `SHA256` contains its lowercase SHA-256 digest. The verifier checks the public files, the offline collection and the decoded champion editor for unexpected paths, credentials, embedded data and request destinations.

Verify the HTML against the tested LOBRC source before updating the public files. The source checks compare the roster and art with the game, and the browser tests cover offline authoring, import and export, roster refresh and the optional Claude and Gemini controls. Keep private drafts, reference pictures, saves and credentials out of the release directory. Add a new version for updated artifact bytes.

After verification on `main`, the Compendium workflow publishes one HTML asset for the version and verifies the checksum of the downloaded asset. The roster feed has its own publisher.
