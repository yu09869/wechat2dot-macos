// Included by LidGuard.m and by the offline test with a fake device.
#include <stdbool.h>

static double cooldown, sleepAt, nextCheck;

static bool wanted(int ac, bool online, int thermal, bool cooling) {
    return ac == 1 && online && thermal >= 0 && thermal < SERIOUS && !cooling;
}

static void releaseAndRecheck(double now) {
    if (restore() && lid() == 1 && !stopping)
        sleepAt = now + 3;
}

static void evaluate(double now, int heat) {
    if (heat >= SERIOUS) cooldown = now + 300;
    int ac = power();
    bool active = marked();
    if (stopping || !wanted(ac, ac == 1 && bridge(), heat, now < cooldown)) {
        if (active) releaseAndRecheck(now);
        if (sleepAt && lid() != 1) sleepAt = 0;
        // A lid-close event that arrived while sleep was disabled may be lost.
        if (sleepAt && now >= sleepAt && !stopping) {
            sleepAt = 0;
            if (lid() == 1 && (power() == 0 || heat >= SERIOUS) && setting() == 0)
                requestSleep();
        }
        return;
    }

    sleepAt = 0;
    if (!active || now >= nextCheck) {
        nextCheck = now + 60;
        // Never take ownership of a pre-existing setting or an unknown state.
        if (setting() != 0 || (!active && !mark())) return;
        if (power() != 1 || stopping || !disableSleep() || setting() != 1 ||
            power() != 1 || stopping) releaseAndRecheck(now);
    }
}
