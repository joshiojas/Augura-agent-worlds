/* Lets the programs on somebody's computer see the clock of their world. WORLD_AHEAD says how many seconds it is ahead.
   Only the time of day moves. The clocks that measure how long something takes stay as they are, so waiting works. */
#define _GNU_SOURCE
#include <stdlib.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

static long ahead(void)
{
    const char *said = getenv("WORLD_AHEAD");
    return said ? atol(said) : 0;
}

int clock_gettime(clockid_t clock, struct timespec *now)
{
    int failed = syscall(SYS_clock_gettime, clock, now);
    if (!failed && (clock == CLOCK_REALTIME || clock == CLOCK_REALTIME_COARSE))
        now->tv_sec += ahead();
    return failed;
}

int gettimeofday(struct timeval *restrict now, void *restrict zone)
{
    int failed = syscall(SYS_gettimeofday, now, zone);
    if (!failed)
        now->tv_sec += ahead();
    return failed;
}

time_t time(time_t *now)
{
    struct timespec real;
    if (clock_gettime(CLOCK_REALTIME, &real))
        return -1;
    if (now)
        *now = real.tv_sec;
    return real.tv_sec;
}
