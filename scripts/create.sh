
#!/bin/bash
set -e

DIR="$HOME/.local/state/ipad-display"
mkdir -p "$DIR"

exec 9>"$DIR/lock"
flock -x 9

PIDFILE="$DIR/pid"

# 已经运行则不重复创建
if [ -s "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    exit 0
fi

BEFORE=$(kscreen-doctor -o)

krfb-virtualmonitor --name iPad --resolution 2360x1640 9>&- &
PID=$!
echo "$PID" > "$PIDFILE"

# 等待新输出出现，最多 10 秒
for i in {1..50}; do
    AFTER=$(kscreen-doctor -o)

    if [ "$AFTER" != "$BEFORE" ] && \
       echo "$AFTER" | grep -q 'iPad'; then
        echo "Virtual display created"
        exit 0
    fi

    if ! kill -0 "$PID" 2>/dev/null; then
        rm -f "$PIDFILE"
        echo "Failed to start virtual display" >&2
        exit 1
    fi

    sleep 0.2
done

kill "$PID" 2>/dev/null || true
rm -f "$PIDFILE"
echo "Timeout creating virtual display" >&2
exit 1
