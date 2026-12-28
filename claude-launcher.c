// Start `claude remote-control` for the duty thread and stay its parent.
// macOS stores the iCloud Drive permission for the program that is responsible for the process: this launcher. It never
// changes, so a new Claude Code version does not bring the prompt back. It must spawn, not exec: after an exec the
// process would be Claude Code itself. Rebuilding it gives it a new signature, and macOS asks once more.
// It passes on a permission, so it only runs Claude Code signed by Anthropic, and only in this one mode.
#include <CoreFoundation/CoreFoundation.h>
#include <Security/Security.h>
#include <errno.h>
#include <limits.h>
#include <pwd.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

#define REQUIREMENT \
    "identifier \"com.anthropic.claude-code\" and anchor apple generic" \
    " and certificate 1[field.1.2.840.113635.100.6.2.6] and certificate leaf[field.1.2.840.113635.100.6.1.13]" \
    " and certificate leaf[subject.OU] = Q6L2SF6YDW"

extern char **environ;
static volatile pid_t child = 0;

static void forward(int sig) { if (child > 0) kill(child, sig); }

static int signed_by_anthropic(const char *path) {
    CFURLRef url = CFURLCreateFromFileSystemRepresentation(NULL, (const UInt8 *)path, (CFIndex)strlen(path), false);
    SecStaticCodeRef code = NULL;
    SecRequirementRef rule = NULL;
    OSStatus s = SecStaticCodeCreateWithPath(url, kSecCSDefaultFlags, &code);
    if (s == errSecSuccess)
        s = SecRequirementCreateWithString(CFSTR(REQUIREMENT), kSecCSDefaultFlags, &rule);
    if (s == errSecSuccess) s = SecStaticCodeCheckValidity(code, kSecCSStrictValidate, rule);
    if (s != errSecSuccess) fprintf(stderr, "claude-launcher: %s failed the signature check (%d)\n", path, (int)s);
    return s == errSecSuccess;
}

int main(int argc, char **argv) {
    if (argc != 2 || strncmp(argv[1], "cse_", 4) != 0) {
        fprintf(stderr, "usage: claude-launcher cse_<session id>\n");
        return 64;
    }
    struct passwd *pw = getpwuid(getuid());  // not $HOME, which the caller could change
    char link[PATH_MAX], path[PATH_MAX];
    if (!pw || snprintf(link, sizeof link, "%s/.local/bin/claude", pw->pw_dir) >= (int)sizeof link || !realpath(link, path)) {
        perror("claude-launcher: ~/.local/bin/claude");
        return 66;
    }
    if (!signed_by_anthropic(path)) return 77;

    int sigs[] = {SIGHUP, SIGINT, SIGQUIT, SIGTERM};
    sigset_t defaults;
    sigemptyset(&defaults);
    for (int i = 0; i < 4; i++) {
        sigaddset(&defaults, sigs[i]);
        // The terminal sends INT and QUIT to the child as well; passing them on would deliver them twice.
        signal(sigs[i], sigs[i] == SIGINT || sigs[i] == SIGQUIT ? SIG_IGN : forward);
    }
    posix_spawnattr_t attr;
    posix_spawnattr_init(&attr);
    posix_spawnattr_setsigdefault(&attr, &defaults);
    posix_spawnattr_setflags(&attr, POSIX_SPAWN_SETSIGDEF);

    char *args[] = {"claude", "remote-control", "--session-id", argv[1], NULL};
    pid_t pid;
    int err = posix_spawn(&pid, path, NULL, &attr, args, environ);
    if (err) {
        fprintf(stderr, "claude-launcher: %s: %s\n", path, strerror(err));
        return 71;
    }
    child = pid;
    int status;
    while (waitpid(pid, &status, 0) < 0)
        if (errno != EINTR) return 71;
    return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
}
