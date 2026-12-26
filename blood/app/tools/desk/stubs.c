// What app.blood asks Android for, answering nothing: the desk drawing never runs an App.
#include <stdint.h>

int blood_android_register_view(uint64_t vm) { (void)vm; return 0; }
uint32_t next_drawn(void) { return 0; }
void next_set_counting(uint32_t on) { (void)on; }
uint32_t next_counting(void) { return 0; }
void next_set_row(uint64_t bounds) { (void)bounds; }
uint64_t next_row(void) { return 0; }
void next_scene_register(uint64_t vm) { (void)vm; }
void next_set_page(float at) { (void)at; }
void next_command_register(uint64_t vm) { (void)vm; }
uint32_t next_command(const uint8_t *json, uint64_t n) { (void)json; (void)n; return 0; }
void next_set_panels(const float *v, uint64_t n) { (void)v; (void)n; }
void next_set_stage(const float *v, uint64_t n) { (void)v; (void)n; }
