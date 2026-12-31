#! /bin/bash
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
echo "Running subscriber with Fast DDS XML configuration from $script_dir/sub.xml"
# NOTE: dds_sub hardcodes load_XML_profiles_file("sub.xml") from its cwd, so do NOT
# also set FASTDDS_DEFAULT_PROFILES_FILE — that auto-loads the same file at factory
# init and the second (explicit) load then reports "profile already added" errors.
exec sudo ip netns exec ns_sub ./dds_sub
