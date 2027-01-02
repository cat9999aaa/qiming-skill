#!/bin/sh
# Standalone Linux release installer. The local developer entry reuses this
# transaction with an explicitly supplied binary. Only a release fetch uses curl.
set -eu
fail() { printf '%s\n' "$1" >&2; exit 1; }

# Full SemVer precedence without machine-width integers or sort -V quirks.
# Force text comparisons even for large decimal identifiers. Ignore build IDs.
order() {
    LC_ALL=C OLD="$1" NEW="$2" awk '
    function parse(v, a,   i,n,p,main,s) {
        if (v !~ /^[0-9A-Za-z.+-]+$/) exit 2
        p=index(v,"+")
        if (p) {
            if (substr(v,p+1) !~ /^[0-9A-Za-z-]+([.][0-9A-Za-z-]+)*$/) exit 2
            v=substr(v,1,p-1)
        }
        p=index(v,"-")
        main=p ? substr(v,1,p-1) : v
        if (split(main,a,/[.]/)!=3) exit 2
        for (i=1;i<=3;i++) if (a[i] !~ /^(0|[1-9][0-9]*)$/) exit 2
        if (!p) return 3
        s=substr(v,p+1)
        if (s !~ /^[0-9A-Za-z-]+([.][0-9A-Za-z-]+)*$/) exit 2
        n=split(s,parts,/[.]/)
        for (i=1;i<=n;i++) {
            if (parts[i] ~ /^0[0-9]+$/) exit 2
            a[i+3]=parts[i]
        }
        return 3+n
    }
    function cmp(x,y,   l,r) {
        l=(x ~ /^[0-9]+$/); r=(y ~ /^[0-9]+$/)
        if (l!=r) return l ? -1 : 1
        if (l && length(x)!=length(y)) return length(x)<length(y) ? -1 : 1
        if (("x" x)==("x" y)) return 0
        return ("x" x)<("x" y) ? -1 : 1
    }
    BEGIN {
        n=parse(ENVIRON["NEW"],a); m=parse(ENVIRON["OLD"],b)
        for(i=1;i<=n && i<=m;i++) if ((c=cmp(a[i],b[i]))!=0) {print c; exit}
        if ((n==3)!=(m==3)) print (n==3 ? 1 : -1)
        else print (n==m ? 0 : (n<m ? -1 : 1))
    }'
}
version_of() {
    test -f "$1" && test -x "$1" && test ! -L "$1" || return 1
    banner=$("$1" --version </dev/null) || return 1
    case "$banner" in "qiming-native "*) printf '%s\n' "${banner#qiming-native }";; *) return 1;; esac
}
# Fixed-file digests allow rollback only from the exact verified installation.
fingerprint() {
    sha256sum < "$1" || return 1
    for file in "$2" "$3"; do
        if test -f "$file"; then sha256sum < "$file" || return 1; else echo absent; fi
    done
}
recover() {
    saved=$tx/saved
    if test ! -d "$saved"; then saved=$backup; fi
    if test -f "$saved/qiming"; then mv -f "$saved/qiming" "$dest" || return 1
    else rm -f "$dest" || return 1; fi
    if test -f "$saved/NOTICES.txt"; then
        install -m 644 "$saved/NOTICES.txt" "$stage_docs" && mv -f "$stage_docs" "$docs" || return 1
    else rm -f "$docs" || return 1; fi
    if test -f "$saved/install.sh"; then
        install -m 755 "$saved/install.sh" "$stage_tool" && mv -f "$stage_tool" "$tool" || return 1
    else rm -f "$tool" || return 1; fi
    if test -d "$tx/older"; then
        if test -d "$backup"; then mv "$backup" "$tx/rejected" || return 1; fi
        mv "$tx/older" "$backup" || return 1
    fi
}
cleanup() {
    rc=$?
    trap - EXIT HUP INT TERM
    if test "$changing" = yes && ! recover; then
        echo "Recovery incomplete; preserved installation files under $tx and $backup." >&2
        exit 1
    fi
    if test -n "$stage_docs"; then rm -f "$stage_docs"; fi
    if test -n "$stage_tool"; then rm -f "$stage_tool"; fi
    if test -n "$tx"; then rm -rf "$tx"; fi
    if test -n "$d"; then rm -rf "$d"; fi
    exit "$rc"
}

prefix=${QIMING_PREFIX:-"$HOME/.local"}
reuse=no
if test "$#" -ge 2 && test "$1" = --prefix; then
    prefix=$2
    shift 2
    if test "$#" -eq 2 && test "$1" = --version; then
        order 0.0.0 "$2" >/dev/null || fail 'Expected a stable version.'
        case "$2" in *[!0-9.]*) fail 'Expected a stable version.';; esac
        QIMING_RELEASE_TAG=v$2
        reuse=yes
        set --
    elif ! (test "$#" -eq 1 && test "$1" = --rollback); then
        fail 'Usage: install.sh --prefix ABS --version X.Y.Z | --prefix ABS --rollback'
    fi
fi
case "$prefix" in /*) :;; *) fail 'QIMING_PREFIX must be an absolute path.';; esac
bin=$prefix/bin
dest=$bin/qiming
docs=$prefix/share/qiming/NOTICES.txt
tool=$prefix/share/qiming/install.sh
backup=$bin/.qiming-rollback
tx= d= stage_docs= stage_tool= changing=no mode=stable
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

if test "$#" -eq 1 && test "$1" = --rollback; then
    mode=rollback
    test -d "$backup" && test ! -L "$backup" || fail 'No verified rollback available.'
    src=$backup/qiming
    notices=$backup/NOTICES.txt
    installer=$backup/install.sh
elif test "$#" -eq 2 && test "$1" = --local-binary; then
    mode=local
    src=$2
    notices=$docs
    installer=$tool
else
    case "$(uname -s)/$(uname -m)" in Linux/x86_64) :;; *) echo 'No verified binary for this OS/architecture. Linux x86_64 (glibc) is the currently tested target.' >&2; exit 2;; esac
    glibc=$(getconf GNU_LIBC_VERSION 2>/dev/null) || { echo 'This Linux build requires glibc 2.36 or newer.' >&2; exit 2; }
    # Compare numeric components; lexical comparison would mistake 2.9 for a new version.
    if ! printf '%s\n' "$glibc" | awk '$1=="glibc" && $2 ~ /^[0-9]+\.[0-9]+(\.[0-9]+)?$/ {split($2,v,"."); if(v[1]+0>2 || (v[1]+0==2 && v[2]+0>=36)) ok=1} END {exit !ok}'; then
        printf 'Unsupported C library (%s). This release requires glibc 2.36 or newer; no system libraries were changed.\n' "$glibc" >&2
        exit 2
    fi
    name=qiming-linux-x86_64
    d=$(mktemp -d)
    if test "$reuse" = yes; then
        # The optional native updater runs this installed copy. Do not fetch code.
        installer=$tool
        extra=
    else
        installer=$d/install.sh
        extra=install.sh
    fi
    if test "$#" -eq 2 && test "$1" = '--local-assets'; then
        mode=assets
        cp -- "$2/$name" "$2/$name.sha256" "$2/qiming-NOTICES.txt" "$2/qiming-NOTICES.txt.sha256" "$2/install.sh" "$2/install.sh.sha256" "$d/"
    elif test "$#" -eq 0; then
        base='https://github.com/cat9999aaa/qiming-skill/releases/latest/download'
        if test -n "${QIMING_RELEASE_TAG:-}"; then
            mode=tag
            case "$QIMING_RELEASE_TAG" in *[!a-zA-Z0-9._+-]*|.|..) echo 'Invalid release tag.' >&2; exit 2;; esac
            base="https://github.com/cat9999aaa/qiming-skill/releases/download/$QIMING_RELEASE_TAG"
        fi
        for asset in "$name" qiming-NOTICES.txt $extra; do
            for f in "$asset" "$asset.sha256"; do
                curl -q -fsSL --proto '=https' --proto-redir '=https' --max-time 120 "$base/$f" -o "$d/$f"
            done
        done
    else
        echo 'Usage: install.sh [--local-assets DIR | --rollback]' >&2; exit 2
    fi
    for asset in "$name" qiming-NOTICES.txt $extra; do
        expected=$(awk -v n="$asset" 'NR==1 && NF==2 && $2==n && length($1)==64 && $1 !~ /[^0-9a-f]/ {s=$1} END {if (NR!=1 || !s) exit 1; print s}' "$d/$asset.sha256")
        observed=$(sha256sum "$d/$asset" | cut -d' ' -f1)
        test "$observed" = "$expected" || { echo 'Checksum mismatch; nothing installed.' >&2; exit 1; }
    done
    chmod 755 "$d/$name"
    src=$d/$name
    notices=$d/qiming-NOTICES.txt
fi

mkdir -p "$bin"
# This private same-filesystem directory also serializes competing installs.
(umask 077; mkdir "$bin/.qiming-install") || fail 'Install in progress or interrupted. Check .qiming-install.'
tx=$bin/.qiming-install
for f in "$backup" "$dest" "$docs" "$src" "$notices" "$tool" "$installer"; do
    test ! -L "$f" || fail 'Refusing to install through a symbolic link.'
done
if test -e "$backup"; then
    test -d "$backup" && test -f "$backup/active.sha256" && test -f "$backup/saved.sha256" ||
        fail 'Unrecognized backup directory.'
    for entry in "$backup"/* "$backup"/.[!.]* "$backup"/..?*; do
        if test -L "$entry"; then fail 'Invalid rollback entry.'; fi
        if test ! -e "$entry"; then continue; fi
        test -f "$entry" || fail 'Invalid rollback entry.'
        case "${entry##*/}" in
            qiming|NOTICES.txt|install.sh|active.sha256|saved.sha256) :;;
            *) fail 'Unrecognized rollback entry.';;
        esac
    done
fi
if test -e "$docs" && test ! -f "$docs"; then fail 'Invalid notices file.'; fi
if test -e "$tool"; then
    test -f "$tool" && test -x "$tool" && test -f "$dest" &&
        grep -q '^# Standalone Linux release installer\.' "$tool" || fail 'Unknown existing installer.'
fi
if test "$reuse" = yes; then test -f "$tool" || fail 'Missing installed updater.'; fi
if test -f "$installer"; then
    grep -q '^# Standalone Linux release installer\.' "$installer" || fail 'Unknown installer format.'
fi
test -f "$src" && test -x "$src" || fail 'Executable not found.'
if test "$mode" = rollback; then
    test -f "$dest" || fail 'No current executable to roll back.'
    fingerprint "$src" "$notices" "$installer" > "$tx/check"
    cmp -s "$tx/check" "$backup/saved.sha256" || fail 'Rollback files changed.'
    fingerprint "$dest" "$docs" "$tool" > "$tx/check"
    cmp -s "$tx/check" "$backup/active.sha256" || fail 'Installed files changed; refusing stale rollback.'
fi
install -m 755 -- "$src" "$tx/new"
cmp -s -- "$src" "$tx/new" || fail 'Staging failed.'
new=$(version_of "$tx/new") || fail 'Unexpected executable; nothing installed.'
old=0.0.0-0
if test -e "$dest"; then
    old=$(version_of "$dest") || fail 'Unknown installed executable; nothing replaced.'
fi
delta=$(order "$old" "$new") || fail 'Unknown or malformed version; nothing replaced.'
if test "$mode" = stable; then
    case "${new%%+*}" in *-*) fail 'A prerelease cannot be installed as stable.';; esac
elif test "$mode" = tag; then
    test "${QIMING_RELEASE_TAG#v}" = "$new" || fail 'Release tag and executable version differ.'
fi
if test "$mode" != rollback && test -e "$dest"; then
    if test "$delta" = -1; then fail "Refusing downgrade $old -> $new. Use a separate prefix."; fi
    if test "$delta" = 0; then
        cmp -s "$dest" "$tx/new" || fail 'Different builds at the same precedence. Use a separate prefix.'
        printf 'Already installed: qiming-native %s\n' "$new"
        exit 0
    fi
fi

mkdir "$tx/saved"
if test -f "$tool"; then install -m 755 "$tool" "$tx/saved/install.sh"; fi
if test -f "$installer" || test -f "$tool"; then
    mkdir -p "$prefix/share/qiming"
    stage_tool=$(mktemp "$prefix/share/qiming/.installer.XXXXXXXX")
    if test -f "$installer"; then install -m 755 "$installer" "$stage_tool"; fi
fi
if test -f "$dest"; then install -m 755 "$dest" "$tx/saved/qiming"; fi
if test -f "$docs"; then install -m 644 "$docs" "$tx/saved/NOTICES.txt"; fi
if test -f "$notices" || test -f "$docs"; then
    mkdir -p "$prefix/share/qiming"
    stage_docs=$(mktemp "$prefix/share/qiming/.notices.XXXXXXXX")
    if test -f "$notices"; then install -m 644 "$notices" "$stage_docs"; fi
fi
if test -f "$tx/saved/qiming"; then
    fingerprint "$tx/saved/qiming" "$tx/saved/NOTICES.txt" "$tx/saved/install.sh" > "$tx/saved/saved.sha256"
fi
fingerprint "$tx/new" "$notices" "$installer" > "$tx/saved/active.sha256"
changing=yes
if test -f "$notices"; then mv -f "$stage_docs" "$docs"
elif test -f "$docs"; then rm -f "$docs"; fi
mv -f "$tx/new" "$dest"
actual=$(version_of "$dest") || fail 'Installed version check failed; restoring previous installation.'
test "$actual" = "$new" || fail 'Version changed; restoring previous installation.'
if test -f "$installer"; then mv -f "$stage_tool" "$tool"
elif test -f "$tool"; then rm -f "$tool"; fi
fingerprint "$dest" "$docs" "$tool" > "$tx/check"
cmp -s "$tx/check" "$tx/saved/active.sha256" || fail 'Installed files differ; restoring previous installation.'
if test -d "$backup"; then mv "$backup" "$tx/older"; fi
if test "$mode" != rollback && test -f "$tx/saved/qiming"; then mv "$tx/saved" "$backup"; fi
changing=no
printf 'qiming-native %s\nInstalled: %s\nTry: %s --help\n' "$new" "$dest" "$dest"
