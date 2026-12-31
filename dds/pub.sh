#! /bin/bash
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
echo "Running publisher with Fast DDS XML configuration from $script_dir/pub.xml"
# NOTE: dds_pub hardcodes load_XML_profiles_file("pub.xml") from its cwd, so do NOT
# also set FASTDDS_DEFAULT_PROFILES_FILE — that auto-loads the same file at factory
# init and the second (explicit) load then reports "profile already added" errors.
sudo ip netns exec ns_pub ./dds_pub
