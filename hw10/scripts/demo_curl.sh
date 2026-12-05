#!/bin/bash
# HW10 demo_curl.sh - GET/POST 200, missing-file 404, all seven 501s, forbidden-country 400
# Every request carries the HW5 headers so the database rows are complete.
source "$(dirname "$0")/common.sh"
U="http://${LB:-$(tfout lb_ip)}"
H=(-H "X-country: Canada" -H "X-client-IP: 203.0.113.7" -H "X-gender: Female" -H "X-age: 26-35"
   -H "X-income: 60k-100k" -H "X-time: $(date -u '+%Y-%m-%d %H:00:00')")
hdrs() { tr -d '\r' | grep -E '^(HTTP|Content-Length|X-Zone|X-Instance)'; }

hr "GET 200       curl -i $U/pages/123.html"
curl -sS -D - -o /tmp/hw10_body "${H[@]}" "$U/pages/123.html" | hdrs; echo "   body: $(head -c 70 /tmp/hw10_body)..."
hr "POST 200      curl -i -X POST -H 'Content-Type: application/json' -d '{\"filename\": \"456.html\"}' $U/"
curl -sS -D - -o /tmp/hw10_body "${H[@]}" -X POST -H "Content-Type: application/json" \
     -d '{"filename": "456.html"}' "$U/" | hdrs; echo "   body: $(head -c 70 /tmp/hw10_body)..."
hr "404           curl -i $U/pages/99999.html"
curl -sS -i "${H[@]}" "$U/pages/99999.html" | tr -d '\r' | grep -E '^(HTTP|X-Instance)|Not Found'
for M in PUT DELETE CONNECT OPTIONS TRACE PATCH; do
  hr "501 $M      curl -i -X $M $U/pages/123.html"
  curl -sS -i "${H[@]}" -X $M "$U/pages/123.html" | tr -d '\r' | grep -E '^(HTTP|X-Instance)|Not Impl'
done
hr "501 HEAD      curl -I $U/pages/123.html"
curl -sS -I "${H[@]}" "$U/pages/123.html" | tr -d '\r' | grep -E '^(HTTP|X-Instance)'
hr "400           curl -i -H 'X-country: Iran' $U/pages/123.html"
curl -sS -i "${H[@]/Canada/Iran}" "$U/pages/123.html" | tr -d '\r' | grep -E '^(HTTP|X-Instance)|Permission'
echo
