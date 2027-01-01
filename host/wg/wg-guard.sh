#!/bin/sh
# Runs INSIDE each wg-easy gateway container, before wg-easy starts and then
# every 10 s. Whatever is set in wg-easy's UI (hooks, AllowedIPs), tunnel
# clients can only reach the listed app ports. Fails closed: if the rules
# cannot be applied, the container does not start.
#
# env WG_CIDR     tunnel subnet, e.g. 10.81.0.0/24
#     WG_GW       gateway's tunnel IP, e.g. 10.81.0.1 (what clients connect to)
#     SHARE_CIDR  internal network shared with the app
#     FORWARDS    "LISTENPORT>APP_IP:APP_PORT ..." (TCP), e.g. "80>172.30.81.10:8096"
#     DNS_IP      optional: the stack's CoreDNS on the share network; clients'
#                 DNS to WG_GW:53 (UDP+TCP) goes there and nowhere else
set -eu
I=iptables

build() {
  $I -N WGGUARD 2>/dev/null || $I -F WGGUARD
  for f in $FORWARDS; do d=${f#*>}
    $I -A WGGUARD -s "$WG_CIDR" -d "${d%:*}" -p tcp --dport "${d##*:}" -j ACCEPT
  done
  for p in ${DNS_IP:+udp tcp}; do
    $I -A WGGUARD -s "$WG_CIDR" -d "$DNS_IP" -p $p --dport 53 -j ACCEPT
  done
  $I -A WGGUARD -d "$WG_CIDR" -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
  # ADMIN_SRC: tunnel address(es) of the admin's device(s); they may open connections to any client (IT support)
  for a in ${ADMIN_SRC:-}; do $I -A WGGUARD -s "$a" -d "$WG_CIDR" -j ACCEPT; done
  $I -A WGGUARD -s "$WG_CIDR" -j DROP          # anything else from a client, incl. client-to-client
  $I -A WGGUARD -d "$WG_CIDR" -j DROP          # nothing may open a connection to a client
  $I -N WGIN 2>/dev/null || $I -F WGIN
  $I -A WGIN -s "$WG_CIDR" -j DROP             # the gateway itself (web UI included) is off limits
  $I -t nat -N WGNAT 2>/dev/null || $I -t nat -F WGNAT
  for f in $FORWARDS; do
    $I -t nat -A WGNAT -s "$WG_CIDR" -d "$WG_GW" -p tcp --dport "${f%%>*}" -j DNAT --to-destination "${f#*>}"
  done
  for p in ${DNS_IP:+udp tcp}; do
    $I -t nat -A WGNAT -s "$WG_CIDR" -d "$WG_GW" -p $p --dport 53 -j DNAT --to-destination "$DNS_IP:53"
  done
  $I -t nat -N WGMASQ 2>/dev/null || $I -t nat -F WGMASQ
  $I -t nat -A WGMASQ -s "$WG_CIDR" -d "$SHARE_CIDR" -j MASQUERADE
}

# keep "-j CHAIN" as rule #1 of a built-in chain, whatever else gets inserted
first() { t=$1 c=$2 j=$3
  [ "$($I -t "$t" -S "$c" | sed -n 2p)" = "-A $c -j $j" ] && return 0
  while $I -t "$t" -D "$c" -j "$j" 2>/dev/null; do :; done
  $I -t "$t" -I "$c" 1 -j "$j"
}
ensure() {
  first filter FORWARD WGGUARD; first filter INPUT WGIN
  first nat PREROUTING WGNAT;   first nat POSTROUTING WGMASQ
}

case ${1:-start} in
  start) build; ensure; echo "wg-guard: rules in place"; ( while sleep 10; do ensure; done ) & ;;
  check) ensure ;;
esac
