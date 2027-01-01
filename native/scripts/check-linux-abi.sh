#!/bin/sh
# The release support floor is Debian 12 / GLIBC 2.36. Host links must not raise it.
set -eu
test "$#" -eq 1 || { echo 'Usage: check-linux-abi.sh BINARY' >&2; exit 2; }
versions=$(LC_ALL=C readelf --wide --version-info "$1")
printf '%s\n' "$versions" | awk '
    /^Version needs section/ { needs=1; next }
    !needs {next}
    /Name: GLIBC_/ {
        for (i=1;i<NF;i++) if ($i=="Name:") {
            v=$(i+1)
            if (v=="GLIBC_ABI_DT_RELR") next
            if (v !~ /^GLIBC_[0-9]+\.[0-9]+(\.[0-9]+)?$/) {
                print "Unexpected glibc version requirement: " v > "/dev/stderr"; bad=1; next
            }
            sub(/^GLIBC_/,"",v); split(v,p,".")
            if (p[1]+0>2 || (p[1]+0==2 && (p[2]+0>36 || (p[2]+0==36 && p[3]+0>0)))) {
                print "Above GLIBC_2.36: GLIBC_" v > "/dev/stderr"; bad=1
            }
            count++
            if (p[1]+0>major || (p[1]+0==major && p[2]+0>minor)) {major=p[1]+0; minor=p[2]+0}
        }
    }
    END {
        if (!count || bad) exit 1
        printf "PASS: required glibc symbol versions at most %d.%d (support floor 2.36).\n",major,minor
    }
'
