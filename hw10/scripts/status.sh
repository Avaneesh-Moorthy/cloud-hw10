#!/bin/bash
# HW10 status.sh - list every HW10 resource (run before and after cleanup)
source "$(dirname "$0")/common.sh"
echo "==> HW10 resources in project $PROJECT_ID ($(date -u '+%Y-%m-%d %H:%M:%S UTC'))"
show() { echo "-- $1"; shift; out=$("$@" 2>/dev/null); [ -n "$out" ] && echo "$out" | sed 's/^/   /' || echo "   (none)"; }
show "VM instances"        gc compute instances list --filter="name~^hw10-" --format="table(name,zone.basename(),status)"
show "disks"               gc compute disks list --filter="name~^hw10-" --format="table(name,zone.basename(),sizeGb)"
show "reserved addresses"  gc compute addresses list --filter="name~^hw10-" --format="table(name,region.basename(),address,status)"
show "forwarding rules"    gc compute forwarding-rules list --filter="name~^hw10-" --format="table(name,IPAddress,target.basename(),backendService.basename())"
show "backend services"    gc compute backend-services list --filter="name~^hw10-" --format="table(name,region.basename())"
show "health checks"       gc compute health-checks list --filter="name~^hw10-" --format="table(name,region.basename())"
show "instance groups"     gc compute instance-groups list --filter="name~^hw10-" --format="table(name,zone.basename())"
show "firewall rules"      gc compute firewall-rules list --filter="name~^hw10-" --format="table(name,sourceRanges.list(),allowed[].map().firewall_rule().list())"
show "Cloud SQL instances (all)" gc sql instances list --format="table(name,databaseVersion,state,settings.activationPolicy)"
show "Pub/Sub topics"      gc pubsub topics list --filter="name~hw10" --format="value(name)"
show "Pub/Sub subscriptions" gc pubsub subscriptions list --filter="name~hw10" --format="value(name)"
show "buckets"             gc storage buckets list --format="value(name)" --filter="name~hw10"
show "service accounts"    gc iam service-accounts list --filter="email~^hw10-" --format="value(email)"
show "secrets"             gc secrets list --filter="name~hw10" --format="value(name)"
echo "-- preserved from earlier homework: gs://cedar-pottery-508921-u1-pages"
gc storage ls gs://cedar-pottery-508921-u1-pages/ 2>/dev/null | head -3 | sed 's/^/   /'
