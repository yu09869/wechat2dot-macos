// No system commands, power API, timers, root access or real files.
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>

enum { SERIOUS = 2 };
static int plugged, closed, disabled, sleeps;
static bool online, marker, stopping, fail, drop, failMark;
static int power(void) { return plugged; }
static int setting(void) { return disabled; }
static int lid(void) { return closed; }
static bool bridge(void) { return online; }
static bool marked(void) { return marker; }
static bool mark(void) { marker = !failMark; return marker; }
static bool restore(void) {
    if (marker) { disabled = 0; marker = false; }
    return true;
}
static void requestSleep(void) { sleeps++; }
static bool disableSleep(void) {
    if (fail) return false;
    disabled = 1;
    if (drop) plugged = 0;
    return true;
}

#include "Policy.h"

int main(void) {
    for (int ac = -1; ac <= 1; ac++)
        for (int b = 0; b <= 1; b++)
            for (int t = -1; t <= 3; t++)
                for (int c = 0; c <= 1; c++)
                    assert(wanted(ac, b, t, c) == (ac == 1 && b && (t == 0 || t == 1) && !c));
    online = true;
    evaluate(10, 0); assert(!disabled && !marker);
    plugged = 1;
    evaluate(11, 0); assert(disabled && marker);
    closed = 1;
    evaluate(12, 0); assert(disabled && !sleeps);
    plugged = 0;
    evaluate(13, 0); assert(!disabled && !marker && !sleeps);
    evaluate(17, 0); assert(sleeps == 1);
    plugged = 1; evaluate(18, 0);
    plugged = 0; evaluate(19, 0);
    closed = 0; evaluate(23, 0); assert(sleeps == 1);
    plugged = 1; evaluate(24, 0);
    online = false; evaluate(25, 0); assert(!disabled);
    online = true; evaluate(26, 0);
    evaluate(27, 2); assert(!disabled);
    evaluate(57, 0); assert(!disabled);
    evaluate(330, 0); assert(disabled && marker);
    stopping = true; evaluate(331, 0); assert(!disabled && !marker);
    stopping = false; disabled = 1; evaluate(332, 0); assert(!marker);
    plugged = 0; evaluate(333, 0); assert(disabled);
    disabled = 0; plugged = 1; fail = true;
    evaluate(334, 0); assert(!disabled && !marker);
    fail = false; drop = true; closed = 1;
    evaluate(335, 0); assert(!disabled && !marker);
    evaluate(339, 0); assert(sleeps == 2);
    drop = false; plugged = 1; failMark = true;
    evaluate(340, 0); assert(!marker && !disabled);
    failMark = false; evaluate(341, 0); assert(marker && disabled);
    plugged = -1; evaluate(342, 0); assert(!marker && !disabled);
    evaluate(346, 0); assert(sleeps == 2);
    puts("Offline policy and transition tests passed.");
}
