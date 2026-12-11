#!/usr/bin/env bash
# Sends normal requests and a few errors to the StudyLog API so that
# metrics, dashboards and logs have something to show.
# Usage: ./scripts/generate_traffic.sh [rounds]   (default 50)

BASE_URL="${BASE_URL:-http://localhost:8000}"
ROUNDS="${1:-50}"
COURSES=(ESOF401 ESOF322 MATH201 PHYS101)
TOPICS=(Docker "GitHub Actions" Prometheus Grafana Loki Testing)

echo "Sending traffic to $BASE_URL for $ROUNDS rounds (Abdullah Alerksousi 20222022033)..."
for i in $(seq 1 "$ROUNDS"); do
  course=${COURSES[$((RANDOM % ${#COURSES[@]}))]}
  topic=${TOPICS[$((RANDOM % ${#TOPICS[@]}))]}
  minutes=$((RANDOM % 90 + 10))

  curl -s -o /dev/null "$BASE_URL/health"
  curl -s -o /dev/null -X POST -H "Content-Type: application/json" \
       -d "{\"course\": \"$course\", \"minutes\": $minutes, \"topic\": \"$topic\"}" "$BASE_URL/sessions"
  curl -s -o /dev/null "$BASE_URL/sessions?course=$course"
  curl -s -o /dev/null "$BASE_URL/sessions/$i"
  curl -s -o /dev/null "$BASE_URL/stats"

  # A few errors on purpose
  if (( i % 5 == 0 )); then
    curl -s -o /dev/null "$BASE_URL/sessions/99999"                                   # 404
    curl -s -o /dev/null -X POST -H "Content-Type: application/json" \
         -d '{"course": "ESOF401", "minutes": 0}' "$BASE_URL/sessions"                 # 400
  fi
  if (( i % 10 == 0 )); then
    curl -s -o /dev/null "$BASE_URL/simulate-error"                                   # 500
  fi
  sleep 0.2
done
echo "Done. Open Grafana (port 3000) to see the results."
