
#!/bin/bash
set -e

DIR="$HOME/.local/state/ipad-display"
PIDFILE="$DIR/pid"

exec 9>"$DIR/lock"
flock -x 9

[ -s "$PIDFILE" ] || exit 0

PID=$(cat "$PIDFILE")

# 只结束对应的虚拟显示器进程
if kill -0 "$PID" 2>/dev/null && \
   tr '\0' ' ' < "/proc/$PID/cmdline" | grep -q krfb-virtualmonitor; then
    kill "$PID"

    for i in {1..50}; do
        kill -0 "$PID" 2>/dev/null || break
        sleep 0.2
    done

    kill -9 "$PID" 2>/dev/null || true
fi

# 等待 KWin 移除输出
for i in {1..50}; do
    if ! kscreen-doctor -o | grep -q 'iPad'; then
        rm -f "$PIDFILE"
        echo "Virtual display destroyed"
        exit 0
    fi
    sleep 0.2
done

echo "Failed to remove virtual display" >&2
exit 1
