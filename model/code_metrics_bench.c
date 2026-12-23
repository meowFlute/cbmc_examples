/*
 * Replays controller inputs logged by sim.py through one version of a controller
 * and times it (driven by code_metrics.py, which builds one binary per version).
 *
 *   bench <inputs> <steps> <replays>
 *
 * Prints one line per replay: nanoseconds per step. That the versions agree is
 * checked by `sim.py --compare`, not here.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#if defined(BENCH_UAV)
#include "uav_ctrl_io.h"
typedef uav_ctrl_in_t in_t;
typedef uav_ctrl_out_t out_t;
#define INIT() uav_ctrl_init()
#define STEP(i, o) uav_ctrl_step((i), (o))
#elif defined(BENCH_FOC)
#include "foc_ctrl_io.h"
typedef foc_ctrl_in_t in_t;
typedef foc_ctrl_out_t out_t;
#define INIT() foc_ctrl_init()
#define STEP(i, o) foc_ctrl_step((i), (o))
#else
#error define BENCH_UAV or BENCH_FOC
#endif

int main(int argc, char **argv)
{
    if (argc != 4)
    {
        return 2;
    }
    const size_t n = strtoul(argv[2], NULL, 10);
    const unsigned long replays = strtoul(argv[3], NULL, 10);
    in_t *in = calloc(n, sizeof *in);
    out_t *out = calloc(n, sizeof *out);
    FILE *f = fopen(argv[1], "rb");
    if (in == NULL || out == NULL || f == NULL || fread(in, sizeof *in, n, f) != n)
    {
        return 3;
    }
    (void)fclose(f);
    for (unsigned long r = 0; r < replays; r++)
    {
        struct timespec a, b;
        INIT();
        (void)clock_gettime(CLOCK_MONOTONIC, &a);
        for (size_t k = 0; k < n; k++)
        {
            STEP(&in[k], &out[k]);
        }
        (void)clock_gettime(CLOCK_MONOTONIC, &b);
        printf("%.4f\n", ((double)(b.tv_sec - a.tv_sec) * 1e9 + (double)(b.tv_nsec - a.tv_nsec)) / (double)n);
    }
    free(in);
    free(out);
    return 0;
}
