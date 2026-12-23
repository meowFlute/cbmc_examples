/* board_main.c: a small "board" built on libsimavr.
 *
 * Loads an AVR ELF, wires part models onto the MCU pins, runs for a fixed amount of
 * *simulated* time (deterministic, no wall-clock), and reports PASS/FAIL via exit code.
 *
 * Parts for the Blinky board:
 *   LED  on PB5 : records edge timestamps (simulated ns)
 *   BUSY on PB4 : firmware raises it while the X2C step runs; the part tracks the
 *                 mean and longest busy time and flags overruns of the tick period
 *
 * Usage: board_blinky <firmware.elf> --tick-us N --sim-ms N --expect-half-ticks N [--tol F] [--vcd out.vcd]
 *
 * "half ticks" = LED half-period measured in X2C_Update() calls, so the check is
 * independent of the tick rate chosen for the target (host reference: ~630).
 */
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <simavr/avr_ioport.h>
#include <simavr/sim_avr.h>
#include <simavr/sim_elf.h>
#include <simavr/sim_time.h>
#include <simavr/sim_vcd_file.h>

#define MAX_EDGES 100000

typedef struct
{
    avr_t *avr;
    uint64_t edge_ns[MAX_EDGES];
    unsigned edges;
    uint64_t busy_rise_ns;
    int busy_high;
    uint64_t busy_max_ns;
    uint64_t busy_rise_cycle;
    uint64_t busy_cycles; /* total over all steps */
    uint64_t busy_steps;
} board_t;

static uint64_t now_ns(avr_t *avr)
{
    return avr_cycles_to_nsec(avr, avr->cycle);
}

static void led_cb(struct avr_irq_t *irq, uint32_t value, void *param)
{
    (void)irq;
    board_t *b = param;
    if (b->edges < MAX_EDGES)
    {
        b->edge_ns[b->edges] = now_ns(b->avr);
    }
    b->edges++;
    printf("%12" PRIu64 " us  LED=%u\n", now_ns(b->avr) / 1000u, value);
}

static void busy_cb(struct avr_irq_t *irq, uint32_t value, void *param)
{
    (void)irq;
    board_t *b = param;
    uint64_t t = now_ns(b->avr);
    if (value)
    {
        b->busy_rise_ns = t;
        b->busy_rise_cycle = b->avr->cycle;
        b->busy_high = 1;
    }
    else if (b->busy_high)
    {
        b->busy_high = 0;
        b->busy_cycles += b->avr->cycle - b->busy_rise_cycle;
        b->busy_steps++;
        if (t - b->busy_rise_ns > b->busy_max_ns)
        {
            b->busy_max_ns = t - b->busy_rise_ns;
        }
    }
}

int main(int argc, char **argv)
{
    const char *fw_path = NULL;
    const char *vcd_path = NULL;
    double tick_us = 200.0;
    double sim_ms = 3000.0;
    double expect_half_ticks = 630.0;
    double tol = 0.01;

    for (int i = 1; i < argc; i++)
    {
        if (!strcmp(argv[i], "--tick-us") && i + 1 < argc)
            tick_us = atof(argv[++i]);
        else if (!strcmp(argv[i], "--sim-ms") && i + 1 < argc)
            sim_ms = atof(argv[++i]);
        else if (!strcmp(argv[i], "--expect-half-ticks") && i + 1 < argc)
            expect_half_ticks = atof(argv[++i]);
        else if (!strcmp(argv[i], "--tol") && i + 1 < argc)
            tol = atof(argv[++i]);
        else if (!strcmp(argv[i], "--vcd") && i + 1 < argc)
            vcd_path = argv[++i];
        else
            fw_path = argv[i];
    }
    if (!fw_path)
    {
        fprintf(stderr, "usage: %s <firmware.elf> [--tick-us N] [--sim-ms N] [--expect-half-ticks N] [--tol F] [--vcd f]\n", argv[0]);
        return 2;
    }

    elf_firmware_t fw;
    memset(&fw, 0, sizeof fw);
    if (elf_read_firmware(fw_path, &fw) != 0)
    {
        fprintf(stderr, "cannot read %s\n", fw_path);
        return 2;
    }
    avr_t *avr = avr_make_mcu_by_name(fw.mmcu);
    if (!avr)
    {
        fprintf(stderr, "unknown mcu '%s'\n", fw.mmcu);
        return 2;
    }
    avr_init(avr);
    avr_load_firmware(avr, &fw);
    avr->log = LOG_WARNING;

    static board_t board;
    board.avr = avr;

    avr_irq_register_notify(avr_io_getirq(avr, AVR_IOCTL_IOPORT_GETIRQ('B'), 5), led_cb, &board);
    avr_irq_register_notify(avr_io_getirq(avr, AVR_IOCTL_IOPORT_GETIRQ('B'), 4), busy_cb, &board);

    avr_vcd_t vcd;
    if (vcd_path)
    {
        avr_vcd_init(avr, vcd_path, &vcd, 1000);
        avr_vcd_add_signal(&vcd, avr_io_getirq(avr, AVR_IOCTL_IOPORT_GETIRQ('B'), 5), 1, "LED");
        avr_vcd_add_signal(&vcd, avr_io_getirq(avr, AVR_IOCTL_IOPORT_GETIRQ('B'), 4), 1, "BUSY");
        avr_vcd_start(&vcd);
    }

    printf("board: %s @ %u Hz, running %.0f ms of simulated time, tick %.0f us\n", fw.mmcu, (unsigned)avr->frequency,
           sim_ms, tick_us);

    const uint64_t end_ns = (uint64_t)(sim_ms * 1e6);
    int state = cpu_Running;
    while (state != cpu_Done && state != cpu_Crashed && now_ns(avr) < end_ns)
    {
        state = avr_run(avr);
    }
    if (vcd_path)
    {
        avr_vcd_stop(&vcd);
    }

    /* ---- verdict ---- */
    int fail = 0;
    if (state == cpu_Crashed)
    {
        printf("FAIL: cpu crashed\n");
        fail = 1;
    }
    unsigned n = board.edges < MAX_EDGES ? board.edges : MAX_EDGES;
    if (n < 5)
    {
        printf("FAIL: only %u LED edges seen\n", n);
        return 1;
    }
    /* skip the first edge pair (startup transient), average the rest */
    double sum_ns = (double)(board.edge_ns[n - 1] - board.edge_ns[1]);
    double half_ns = sum_ns / (double)(n - 2);
    double half_ticks = half_ns / (tick_us * 1000.0);
    double busy_us = (double)board.busy_max_ns / 1000.0;

    printf("edges=%u  mean half-period=%.3f ms = %.2f ticks (expect %.2f +/- %.1f%%)\n", n, half_ns / 1e6, half_ticks,
           expect_half_ticks, tol * 100.0);
    printf("longest X2C step = %.1f us (tick period %.0f us)\n", busy_us, tick_us);
    printf("mean X2C step = %.1f cycles over %" PRIu64 " steps\n",
           board.busy_steps ? (double)board.busy_cycles / (double)board.busy_steps : 0.0, board.busy_steps);

    double err = (half_ticks - expect_half_ticks) / expect_half_ticks;
    if (err < -tol || err > tol)
    {
        printf("FAIL: blink rate differs from reference\n");
        fail = 1;
    }
    if (busy_us >= tick_us)
    {
        printf("FAIL: X2C step does not fit in the tick period (overrun)\n");
        fail = 1;
    }
    printf("%s\n", fail ? "FAIL" : "PASS");
    return fail;
}
