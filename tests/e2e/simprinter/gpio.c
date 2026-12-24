// Simulated pins for tests/e2e/simprinter.py, in the place of Klipper's src/linux/gpio.c (Kevin O'Connor, GNU GPLv3), whose
// functions these are. The steps are counted, the endstops and the probe answer from the position they give, and the time a
// heater's pin is on warms its sensor (analog.c). The pins are the ones of simprinter/printer.cfg.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <time.h>
#include "command.h"
#include "gpio.h"
#include "internal.h"
#include "sched.h"

DECL_ENUMERATION_RANGE("pin", "gpio0", GPIO(0, 0), MAX_GPIO_LINES);

struct gpio_line { int offset; int state; double on, since; };
static struct gpio_line lines[MAX_GPIO_LINES];
// position in steps of X Y Z E (step, dir pins: 1/2 5/6 9/10 13/14); it starts away from the endstops
static long pos[4] = { 1000, 1000, 2000, 0 };
#define PER_MM 20.0
#define PER_MM_Z 100.0

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec * 1e-9; }

double sim_on_time(int pin) { // seconds this pin has been on, up to now
    struct gpio_line *l = &lines[pin];
    return l->on + (l->state ? now() - l->since : 0.);
}

static void set(struct gpio_line *l, uint8_t val) {
    val = !!val;
    if (val == l->state) return;
    double t = now();
    if (l->state) l->on += t - l->since;
    l->since = t;
    l->state = val;
    int p = l->offset;
    if (val && (p == 1 || p == 5 || p == 9 || p == 13)) pos[(p - 1) / 4] += lines[p + 1].state ? 1 : -1;
}

struct gpio_out gpio_out_setup(uint32_t pin, uint8_t val) {
    if (pin >= MAX_GPIO_LINES) shutdown("Not an output pin");
    lines[pin].offset = pin;
    struct gpio_out g = { .line = &lines[pin] };
    gpio_out_reset(g, val);
    return g;
}
void gpio_out_reset(struct gpio_out g, uint8_t val) { set(g.line, val); }
void gpio_out_write(struct gpio_out g, uint8_t val) { set(g.line, val); }
void gpio_out_toggle_noirq(struct gpio_out g) { set(g.line, !g.line->state); }
void gpio_out_toggle(struct gpio_out g) { gpio_out_toggle_noirq(g); }
struct gpio_in gpio_in_setup(uint32_t pin, int8_t pull_up) {
    if (pin >= MAX_GPIO_LINES) shutdown("Not an input pin");
    lines[pin].offset = pin;
    return (struct gpio_in){ .line = &lines[pin] };
}
void gpio_in_reset(struct gpio_in g, int8_t pull_up) { }

uint8_t gpio_in_read(struct gpio_in g) {
    double x = pos[0] / PER_MM, y = pos[1] / PER_MM, z = pos[2] / PER_MM_Z;
    switch (g.line->offset) {
    case 4: return x <= 0;
    case 8: return y <= 0;
    case 12: return z <= 1. + 0.12 * sin(x / 40.) + 0.08 * cos(y / 55.); // the probe: 1 mm above a bed that is not flat
    case 21: { FILE *f = fopen("/tmp/simprinter_no_filament", "r"); if (f) fclose(f); return f == NULL; }
    }
    return 0;
}
