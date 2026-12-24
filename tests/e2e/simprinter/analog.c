// Simulated sensors for tests/e2e/simprinter.py, in the place of Klipper's src/linux/analog.c (Kevin O'Connor, GNU GPLv3), whose
// functions these are. Two heaters (pins 16 and 17) warm two masses; one count is 0.1 C.
#include <math.h>
#include <time.h>
#include "command.h"
#include "gpio.h"
#include "internal.h"
#include "sched.h"
DECL_CONSTANT("ADC_MAX", 4095);
#define ANALOG_START (1<<12)
DECL_ENUMERATION_RANGE("pin", "analog0", ANALOG_START, 8);
double sim_on_time(int pin);
static double temp[8] = { 24., 23., 41., 25., 25., 25., 25., 25. }, on[8], at[8];
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec * 1e-9; }
struct gpio_adc gpio_adc_setup(uint32_t pin) { return (struct gpio_adc){ .fd = pin - ANALOG_START }; }
uint32_t gpio_adc_sample(struct gpio_adc g) { return 0; }
uint16_t gpio_adc_read(struct gpio_adc g) {
    int i = g.fd;
    double t = now(), dt = at[i] ? t - at[i] : 0.;
    at[i] = t;
    if (i < 2) {
        double heat = sim_on_time(16 + i), used = heat - on[i];
        on[i] = heat;
        temp[i] += used * (i ? 9. : 25.) - dt * (temp[i] - 23.) * (i ? 0.02 : 0.03);
    }
    return (uint16_t)(temp[i] * 10. + .5);
}
void gpio_adc_cancel_sample(struct gpio_adc g) { }
