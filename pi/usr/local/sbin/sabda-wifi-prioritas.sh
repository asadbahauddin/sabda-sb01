#!/bin/sh
# Netplan 1.1 tidak punya prioritas WiFi: set langsung di wpa_supplicant.
# asad (hotspot) = 10, UTM-LabEksak = 1  -> bila keduanya terlihat, asad dipilih.
W="wpa_cli -p /run/wpa_supplicant -i wlan0"
i=0
until $W ping >/dev/null 2>&1; do i=$((i+1)); [ $i -ge 30 ] && exit 1; sleep 1; done
$W list_networks | tail -n +2 | while IFS="$(printf '\t')" read -r id ssid rest; do
    case "$ssid" in
        asad)         $W set_network "$id" priority 10 >/dev/null ;;
        UTM-LabEksak) $W set_network "$id" priority 1  >/dev/null ;;
    esac
done
