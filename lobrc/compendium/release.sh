#!/usr/bin/env bash
set -euo pipefail

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

directory=lobrc/compendium
version_file="$directory/VERSION"
checksum_file="$directory/SHA256"
version=$(<"$version_file")
expected_checksum=$(<"$checksum_file")
[[ $version =~ ^[0-9]+([.][0-9]+)+$ ]] || fail "Invalid Compendium version."
[[ $expected_checksum =~ ^[a-f0-9]{64}$ ]] || fail "Invalid Compendium checksum."

filename="LOBRC_Compendium_Friends_${version}.html"
asset="$directory/$filename"
tag="lobrc-compendium-friends-$version"
title="LOBRC Compendium Friends $version"
commit=$(git rev-parse HEAD)
releases="repos/${GITHUB_REPOSITORY:?}/releases"

require_current_main() {
    local remote_main
    remote_main=$(git ls-remote --exit-code origin refs/heads/main)
    local tip=${remote_main%%$'\t'*}
    if [[ $tip != "$commit" ]]; then
        [[ $tip =~ ^[a-f0-9]{40}$ ]] || fail "Could not read the publication branch."
        git fetch --no-tags --depth=1 origin "$tip"
        git diff --quiet "$tip" "$commit" -- "$directory" .github/workflows/lobrc-compendium.yml ||
            fail "The release files or publisher have changed on main."
    fi
}

verify_checksum() {
    local actual
    actual=$(sha256sum -- "$1")
    [[ ${actual%% *} == "$expected_checksum" ]] ||
        fail "Compendium checksum mismatch. Keep an existing release intact and use a new version for changed bytes."
}

tag_commit() {
    git ls-remote --tags origin "refs/tags/$tag" "refs/tags/$tag^{}" |
        awk -v ref="refs/tags/$tag" '
            $2 == ref { direct = $1 }
            $2 == ref "^{}" { peeled = $1 }
            END { print (peeled ? peeled : direct) }
        '
}

verify_payload_commit() {
    local source="$1"
    [[ $source =~ ^[a-f0-9]{40}$ ]] || fail "Missing or invalid release source commit."
    if ! git cat-file -e "$source^{commit}" 2>/dev/null; then
        git fetch --no-tags --depth=1 origin "$source"
    fi
    git diff --quiet "$source" "$commit" -- "$version_file" "$checksum_file" "$asset" ||
        fail "The existing tag or draft already uses this version for different release files."
}

verify_metadata() {
    jq -e --arg tag "$tag" --arg title "$title" '
        .tag_name == $tag and .name == $title and .prerelease == false
    ' <<<"$release" >/dev/null || fail "Unexpected metadata for $tag."
}

verify_download() {
    local asset_id
    asset_id=$(jq -er --arg name "$filename" '
        .assets | select(length == 1) | .[0] |
        select(.name == $name and .state == "uploaded") | .id
    ' <<<"$release") || fail "Expected a single uploaded release asset named $filename."
    gh api -H 'Accept: application/octet-stream' "$releases/assets/$asset_id" > "$download"
    verify_checksum "$download"
}

require_current_main
verify_checksum "$asset"
download=$(mktemp)
trap 'rm -f -- "$download"' EXIT

# List releases as the publishing user so a previous draft can be resumed.
matching=$(gh api --paginate "$releases?per_page=100" --jq '.[]' |
    jq -sc --arg tag "$tag" '[.[] | select(.tag_name == $tag)]')
count=$(jq 'length' <<<"$matching")
remote_tag=$(tag_commit)

case "$count" in
    0)
        [[ -z $remote_tag ]] || fail "Tag $tag exists without a matching release."
        require_current_main
        release=$(gh api --method POST "$releases" \
            -f tag_name="$tag" -f target_commitish="$commit" -f name="$title" \
            -F draft=true -F prerelease=false -f make_latest=false \
            -f body="Download $filename and open it locally. You need the access file from the owner to unlock it. Keep that file private. Champion creation and ZIP export work offline in your browser and require no authoring service.")
        ;;
    1)
        release=$(jq -c '.[0]' <<<"$matching")
        ;;
    *)
        fail "More than one release uses $tag."
        ;;
esac

verify_metadata
release_id=$(jq -er '.id' <<<"$release")
if [[ $(jq -er '.draft | tostring' <<<"$release") == false ]]; then
    verify_payload_commit "$remote_tag"
    verify_download
    require_current_main
    printf '%s\n' "$tag is already published and verified."
    exit 0
fi

verify_payload_commit "$(jq -er '.target_commitish' <<<"$release")"
if [[ -n $remote_tag ]]; then
    verify_payload_commit "$remote_tag"
fi

if [[ $(jq '.assets | length' <<<"$release") == 0 ]]; then
    require_current_main
    gh release upload "$tag" "$asset" --repo "$GITHUB_REPOSITORY"
    release=$(gh api "$releases/$release_id")
    verify_metadata
fi
verify_download

require_current_main
gh api --method PATCH "$releases/$release_id" -F draft=false -f make_latest=false >/dev/null
release=$(gh api "$releases/$release_id")
verify_metadata
jq -e '.draft == false' <<<"$release" >/dev/null || fail "Expected a published release."
verify_payload_commit "$(tag_commit)"
verify_download
printf '%s\n' "Published and verified $tag."
