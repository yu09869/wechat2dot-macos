#import <Foundation/Foundation.h>
#import <IOKit/IOKitLib.h>
#import <IOKit/ps/IOPowerSources.h>
#import <IOKit/ps/IOPSKeys.h>
#include <dispatch/dispatch.h>
#include <fcntl.h>
#include <libproc.h>
#include <pwd.h>
#include <signal.h>
#include <sys/stat.h>
#include <unistd.h>

// No IPC, network, user-supplied command or bridge data. Only launchd's fixed
// service label, the installer's numeric account ID and a process path match.
static const char *owned = "/private/var/db/local.wechat2dot.lid.owned";
static uid_t bridgeUID;
static volatile sig_atomic_t stopping;
static void stop_requested(int sig) { (void)sig; stopping = 1; }

static int run(NSString *program, NSArray<NSString *> *args, NSString **out) {
    NSTask *task = [NSTask new];
    task.executableURL = [NSURL fileURLWithPath:program];
    task.arguments = args;
    task.environment = @{@"PATH": @"/usr/bin:/bin:/usr/sbin:/sbin", @"LC_ALL": @"C"};
    task.standardInput = NSFileHandle.fileHandleWithNullDevice;
    task.standardError = NSFileHandle.fileHandleWithNullDevice;
    NSPipe *pipe = [NSPipe pipe];
    task.standardOutput = pipe;
    if (![task launchAndReturnError:NULL]) return -1;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 4*NSEC_PER_SEC),
                   dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        if (task.running) [task terminate];
    });
    NSData *data = [pipe.fileHandleForReading readDataToEndOfFile];
    [task waitUntilExit];
    if (out) *out = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    return task.terminationStatus;
}

static int setting(void) {
    NSString *output = nil;
    if (run(@"/usr/bin/pmset", @[@"-g"], &output)) return -1;
    for (NSString *line in [output componentsSeparatedByString:@"\n"]) {
        int n = -1;
        if (sscanf(line.UTF8String, " SleepDisabled %d", &n) == 1 && (n == 0 || n == 1))
            return n;
    }
    return -1;
}

static int power(void) {
    CFTypeRef info = IOPSCopyPowerSourcesInfo();
    if (!info) return -1;
    CFStringRef src = IOPSGetProvidingPowerSourceType(info);
    int value = src && CFEqual(src, CFSTR(kIOPSACPowerValue)) ? 1 :
                src && CFEqual(src, CFSTR(kIOPSBatteryPowerValue)) ? 0 : -1;
    CFRelease(info);
    return value;
}

static int lid(void) {
    io_service_t obj = IOServiceGetMatchingService(kIOMainPortDefault,
                                                   IOServiceMatching("IOPMrootDomain"));
    if (!obj) return -1;
    CFTypeRef v = IORegistryEntryCreateCFProperty(obj, CFSTR("AppleClamshellState"),
                                                 kCFAllocatorDefault, 0);
    IOObjectRelease(obj);
    int value = v && CFGetTypeID(v) == CFBooleanGetTypeID() ?
                (CFBooleanGetValue(v) ? 1 : 0) : -1;
    if (v) CFRelease(v);
    return value;
}

static bool bridge(void) {
    struct stat st;
    if (stat("/dev/console", &st) || st.st_uid != bridgeUID || lid() < 0) return false;
    struct passwd *pw = getpwuid(bridgeUID);
    if (!pw || !pw->pw_dir || pw->pw_dir[0] != '/') return false;
    NSString *home = [NSString stringWithUTF8String:pw->pw_dir];
    if (!home) return false;
    NSString *client = [home stringByAppendingPathComponent:
                        @".local/share/wechat2dot/tunnel/tunnel-client"];
    NSString *target = [NSString stringWithFormat:@"gui/%u/local.wechat2dot.bridge", bridgeUID];
    NSString *output = nil;
    if (run(@"/bin/launchctl", @[@"print", target], &output)) return false;
    if (![output containsString:@"state = running"]) return false;
    for (NSString *line in [output componentsSeparatedByString:@"\n"]) {
        int pid = 0;
        if (sscanf(line.UTF8String, " pid = %d", &pid) == 1 && pid > 1) {
            char path[PROC_PIDPATHINFO_MAXSIZE] = {0};
            struct proc_bsdinfo info = {0};
            return proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, &info, sizeof(info)) == sizeof(info)
                && info.pbi_uid == bridgeUID && proc_pidpath(pid, path, sizeof(path)) > 0
                && !strcmp(path, client.fileSystemRepresentation);
        }
    }
    return false;
}

// The root-only marker survives a crash. An existing SleepDisabled=1
// without our marker belongs to another administrator or application.
static bool marked(void) {
    struct stat st;
    return !lstat(owned, &st) && S_ISREG(st.st_mode) && st.st_uid == 0 && st.st_nlink == 1;
}

static bool mark(void) {
    int fd = open(owned, O_CREAT | O_EXCL | O_WRONLY | O_NOFOLLOW, 0600);
    if (fd < 0) return false;
    int result = fsync(fd);
    close(fd);
    if (result) unlink(owned);
    return result == 0;
}

static bool restore(void) {
    if (!marked()) return true;
    if (setting() != 0) {
        if (run(@"/usr/bin/pmset", @[@"-a", @"disablesleep", @"0"], NULL)
            || setting() != 0) return false;
    }
    return unlink(owned) == 0;
}

static bool disableSleep(void) {
    return run(@"/usr/bin/pmset", @[@"-a", @"disablesleep", @"1"], NULL) == 0;
}

static void requestSleep(void) { run(@"/usr/bin/pmset", @[@"sleepnow"], NULL); }

enum { SERIOUS = NSProcessInfoThermalStateSerious };
#include "Policy.h"

static void update(void) {
    static bool updating;
    if (updating) return;
    updating = true;
    NSProcessInfo *proc = NSProcessInfo.processInfo;
    evaluate(proc.systemUptime, (int)proc.thermalState);
    updating = false;
}
static void changed(void *context) { (void)context; update(); }

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc == 2 && !strcmp(argv[1], "--check")) {
            bridgeUID = getuid();
            printf("ac=%d lid_closed=%d bridge=%d thermal=%ld sleep_disabled=%d owned=%d\n",
                   power(), lid(), bridge(), (long)NSProcessInfo.processInfo.thermalState,
                   setting(), marked());
            return 0;
        }
        if (argc != 3 || strcmp(argv[1], "--uid") || geteuid() != 0) return 1;
        char *end = NULL;
        unsigned long u = strtoul(argv[2], &end, 10);
        if (*end || u == 0 || u >= UINT32_MAX) return 1;
        bridgeUID = (uid_t)u;
        umask(077);
        signal(SIGTERM, stop_requested);
        signal(SIGINT, stop_requested);
        signal(SIGHUP, stop_requested);
        CFRunLoopSourceRef source = IOPSNotificationCreateRunLoopSource(changed, NULL);
        if (source) CFRunLoopAddSource(CFRunLoopGetCurrent(), source, kCFRunLoopDefaultMode);
        while (!stopping) {
            @autoreleasepool {
                update();
                if (!stopping)
                    CFRunLoopRunInMode(kCFRunLoopDefaultMode, sleepAt ? 1.0 : 5.0, true);
            }
        }
        if (source) CFRelease(source);
        return restore() ? 0 : 1;
    }
}
