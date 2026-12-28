// Draws the scene to a PNG on a desk, through the same calls the phone makes, and prints what a frame costs here.
//   render OUT.png [time_of_day] [start] [page] [calm] [WxH] [seconds] [theme_strength sky horizon ground accent]
// Signal is asked for with the environment: AGENTS=0..8 picks it, TOUCH=x,y,seconds sends a ring that long before the
// end, FRAMES=1 writes every frame as raw RGBA to OUT instead of one PNG, SWITCH=n goes to the land and back n times. KIND=2 is Glass.
// YEAR=spring,autumn,winter[,day] is the time of year, 0..1 each; day as ../year.blood numbers them.
// AMBIENCE and AMBIENCE_THEN set the weather and the music, now and later (see below).
// TILT=x,y leans the view as a finger or the phone's tilt would, each -1..1. A calm still ignores it.
// LAMPS=0..8 gives the land that many agents.
// TO=kind,seconds hands over to another scene that long before the end, and again for each more of them after a space.
// PET=state,weather,hat,touches,busy,look_x,look_y puts Bloody in (../pet.blood); PET_AT=feet,tall[,head[,x]] places him, PET_CHEAP=1
// is him on a warm phone, PET_TOUCH=seconds taps him that long before the end.
// BEDSIDE=WxH frames the still as the screen saver does (../host/bedside_still.h).
// STAGE is what the interface tells the stages (KIND=3 Strand, 4 Cast, 5 Workshop, 6 Voyage), as words apart:
//   clock=x,y,w,h digits=0941 views=home,sessions,sheet,other text=1.3 needs=1 weather=2 night=1 charge=0.6 charging=1 mark=kind,x,y,w,h[,weight]
// with `mark` once for each, and `then=seconds,digits` to change the minute that long before the end.
// REST=seconds,HHMM hides the scene that long before the end, lets an hour pass and shows it again at that time.
// AMBIENCE=rain,snow,cloud,fog,sun,wind[,playing,rrggbb,indoors] is the weather and the music (`OpagentAmbience`).
// PANELS=x,y,w,h,corner,strength puts a panel over it, and more after spaces.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "../host/scene.h"
#include "../host/bedside_still.h"

static uint32_t crc_table[256];

static uint32_t crc(uint32_t c, const uint8_t *p, size_t n) {
    for (size_t i = 0; i < n; i++) c = crc_table[(c ^ p[i]) & 0xff] ^ (c >> 8);
    return c;
}

static void big_endian(uint8_t *p, uint32_t v) { for (int i = 0; i < 4; i++) p[i] = (uint8_t)(v >> (24 - 8 * i)); }

static void chunk(FILE *f, const char *type, const uint8_t *data, uint32_t n) {
    uint8_t word[4];
    big_endian(word, n);
    fwrite(word, 1, 4, f);
    fwrite(type, 1, 4, f);
    if (n) fwrite(data, 1, n, f);
    uint32_t c = crc(0xffffffffu, (const uint8_t *)type, 4);
    big_endian(word, ~crc(c, data, n));
    fwrite(word, 1, 4, f);
}

// PNG with stored (uncompressed) deflate blocks: no library needed.
static bool write_png(const char *path, const uint8_t *rgba, uint32_t w, uint32_t h) {
    for (uint32_t i = 0; i < 256; i++) {
        uint32_t c = i;
        for (int k = 0; k < 8; k++) c = c & 1 ? 0xedb88320u ^ (c >> 1) : c >> 1;
        crc_table[i] = c;
    }
    size_t row = (size_t)w * 4 + 1, raw = row * h;
    uint8_t *z = malloc(raw + (raw / 65535 + 1) * 5 + 6), *o = z;
    if (z == NULL) return false;
    *o++ = 0x78;
    *o++ = 0x01;
    uint32_t a = 1, b = 0;
    size_t left = 0;
    for (size_t i = 0; i < raw; i++) {
        if (left == 0) {
            left = raw - i < 65535 ? raw - i : 65535;
            *o++ = i + left == raw;
            *o++ = (uint8_t)left;
            *o++ = (uint8_t)(left >> 8);
            *o++ = (uint8_t)~left;
            *o++ = (uint8_t)(~left >> 8);
        }
        uint8_t v = i % row == 0 ? 0 : rgba[i / row * w * 4 + i % row - 1];
        *o++ = v;
        left--;
        a = (a + v) % 65521;
        b = (b + a) % 65521;
    }
    big_endian(o, b << 16 | a);
    o += 4;
    FILE *f = fopen(path, "wb");
    if (f == NULL) { free(z); return false; }
    uint8_t head[13] = { [8] = 8, [9] = 6 };
    big_endian(head, w);
    big_endian(head + 4, h);
    fwrite("\x89PNG\r\n\x1a\n", 1, 8, f);
    chunk(f, "IHDR", head, 13);
    chunk(f, "IDAT", z, (uint32_t)(o - z));
    chunk(f, "IEND", NULL, 0);
    free(z);
    bool ok = !ferror(f);
    return fclose(f) == 0 && ok;
}

static double ms_now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec * 1e3 + (double)t.tv_nsec / 1e6;
}

// Digits as typed, "0941" or "_941", to four bits each.
static uint32_t digits_of(const char *text) {
    uint32_t packed = 0;
    for (int i = 0; i < 4; i++) {
        char c = *text ? *text++ : '_';
        packed = packed << 4 | (c >= '0' && c <= '9' ? (uint32_t)(c - '0') : 0xfu);
    }
    return packed;
}

// Reads STAGE. A word it doesn't know ends the run.
static bool read_stage(const char *text, OpagentStage *s, float *then_left, uint32_t *then_digits) {
    char word[128];
    int used = 0;
    while (sscanf(text, " %127s%n", word, &used) == 1) {
        text += used;
        OpagentMark m = { .weight = 1.0f };
        char digits[8];
        if (sscanf(word, "clock=%f,%f,%f,%f", &s->clock_x, &s->clock_y, &s->clock_w, &s->clock_h) == 4) continue;
        if (sscanf(word, "digits=%7s", digits) == 1) { s->digits = digits_of(digits); continue; }
        if (sscanf(word, "then=%f,%7s", then_left, digits) == 2) { *then_digits = digits_of(digits); continue; }
        if (sscanf(word, "views=%f,%f,%f,%f", &s->home, &s->sessions, &s->sheet, &s->other) == 4) continue;
        if (sscanf(word, "text=%f", &s->text) == 1 || sscanf(word, "needs=%u", &s->needs) == 1
            || sscanf(word, "weather=%u", &s->weather) == 1 || sscanf(word, "night=%u", &s->night) == 1
            || sscanf(word, "charge=%f", &s->charge) == 1 || sscanf(word, "charging=%u", &s->charging) == 1) continue;
        if (sscanf(word, "mark=%u,%f,%f,%f,%f,%f", &m.kind, &m.x, &m.y, &m.w, &m.h, &m.weight) >= 5
            && s->mark_count < STAGE_MARKS) { s->marks[s->mark_count++] = m; continue; }
        fprintf(stderr, "STAGE: what is %s?\n", word);
        return false;
    }
    return true;
}

static void toy_of(const char *at, float toy[12]) {
    memset(toy, 0, 12 * sizeof(float));
    for (int i = 0; i < 12 && *at; i++) {
        char *end;
        toy[i] = strtof(at, &end);
        at = *end == ',' ? end + 1 : end;
    }
}

int main(int argc, char **argv) {
    if (argc < 2) { fprintf(stderr, "usage: render OUT.png [time] [start] [page] [calm] [WxH] [seconds] [strength sky horizon ground accent]\n"); return 2; }
    float number[4] = { 0.76f, 0.0f, 0.0f, 0.0f };
    for (int i = 0; i < 4 && i + 2 < argc; i++) number[i] = strtof(argv[i + 2], NULL);
    unsigned w = 1080, h = 2340;
    if (argc > 6 && sscanf(argv[6], "%ux%u", &w, &h) != 2) return 2;
    float seconds = argc > 7 ? strtof(argv[7], NULL) : 1.0f;
    OpagentSceneState state = { .time_of_day = number[0], .page = number[2], .calm = number[3] != 0.0f };
    if (argc > 12) {
        state.theme_strength = strtof(argv[8], NULL);
        uint32_t *colour[] = { &state.sky, &state.horizon, &state.ground, &state.accent };
        for (int i = 0; i < 4; i++) *colour[i] = (uint32_t)strtoul(argv[9 + i], NULL, 16);
    }
    const char *agents = getenv("AGENTS"), *touch = getenv("TOUCH"), *switches = getenv("SWITCH"), *tilt = getenv("TILT");
    if (tilt && sscanf(tilt, "%f,%f", &state.pointer_x, &state.pointer_y) != 2) return 2;
    float touch_x = 0.5f, touch_y = 0.6f, touch_left = -1.0f;
    struct { unsigned kind; float left; } to[8];
    uint32_t moves = 0;
    for (const char *at = getenv("TO"); at && moves < 8 && sscanf(at, "%u,%f", &to[moves].kind, &to[moves].left) == 2; moves++) {
        at = strchr(at, ' ');
        if (at++ == NULL) { moves++; break; }
    }
    OpagentPanel panels[SCENE_PANELS];
    uint32_t panel_count = 0;
    for (const char *at = getenv("PANELS"); at && panel_count < SCENE_PANELS;) {
        OpagentPanel *p = &panels[panel_count];
        if (sscanf(at, "%f,%f,%f,%f,%f,%f", &p->x, &p->y, &p->w, &p->h, &p->corner, &p->strength) != 6) return 2;
        panel_count++;
        at = strchr(at, ' ');
        if (at) at++;
    }
    if (agents) { state.kind = SCENE_SIGNAL; state.agents = (uint32_t)strtoul(agents, NULL, 10); }
    if (getenv("LAMPS")) state.agents = (uint32_t)strtoul(getenv("LAMPS"), NULL, 10); // Land with agents
    if (getenv("KIND")) state.kind = (uint32_t)strtoul(getenv("KIND"), NULL, 10);
    float spring, autumn, winter;
    unsigned day = 0;
    if (getenv("YEAR") && sscanf(getenv("YEAR"), "%f,%f,%f,%u", &spring, &autumn, &winter, &day) >= 3)
        state.year = (uint32_t)(spring * 255.0f) | (uint32_t)(autumn * 255.0f) << 8 | (uint32_t)(winter * 255.0f) << 16 | day << 24;
    if (touch && sscanf(touch, "%f,%f,%f", &touch_x, &touch_y, &touch_left) != 3) return 2;
    OpagentPet pet = { .feet = 0.775f, .tall = 0.14f, .shown = 1, .cheap = getenv("PET_CHEAP") != NULL };
    const char *him = getenv("PET"), *tap = getenv("PET_TOUCH");
    if (him && sscanf(him, "%u,%u,%u,%u,%f,%f,%f", &pet.state, &pet.weather, &pet.hat, &pet.touches, &pet.busy, &pet.look_x,
            &pet.look_y) != 7) return 2;
    if (getenv("PET_AT") && sscanf(getenv("PET_AT"), "%f,%f,%f,%f", &pet.feet, &pet.tall, &pet.head, &pet.x) < 2) return 2;
    pet.roams = pet.head > 0.0f; // given room above him: his own page
    pet.suit = getenv("PET_SUIT") ? strtof(getenv("PET_SUIT"), NULL) : 0.0f;
    if (getenv("PET_FEEL")) pet.feel = (uint32_t)strtoul(getenv("PET_FEEL"), NULL, 10);
    // PET_TOY: `OpagentPet.toy`, twelve numbers with commas. PET_TOYS=file: a line of them for each frame, for a film.
    if (getenv("PET_TOY")) toy_of(getenv("PET_TOY"), pet.toy);
    FILE *toys = getenv("PET_TOYS") ? fopen(getenv("PET_TOYS"), "r") : NULL;
    const float tap_left = tap ? strtof(tap, NULL) : -1.0f;
    OpagentStage stage = { .digits = 0x0941, .home = 1.0f, .text = 1.0f, .clock_x = 0.08f, .clock_y = 0.09f, .clock_w = 0.6f,
        .clock_h = 0.09f };
    const char *told = getenv("STAGE");
    float then_left = -1.0f;
    uint32_t then_digits = 0;
    if (told && !read_stage(told, &stage, &then_left, &then_digits)) return 2;
    // STAGE_THEN="left words…": a whole other STAGE with `left` seconds to go, to see the page follow it.
    OpagentStage later = stage;
    float later_left = -1.0f, ignored_left;
    uint32_t ignored_digits;
    const char *second = getenv("STAGE_THEN");
    int skip = 0;
    if (second) {
        later.mark_count = 0;
        if (sscanf(second, "%f%n", &later_left, &skip) != 1 || !read_stage(second + skip, &later, &ignored_left, &ignored_digits))
            return 2;
    }
    // BEDSIDE=WxH writes the screen saver's framing of the picture at that size instead; give 1080x2340 as WxH.
    unsigned bed_w = 0, bed_h = 0;
    const OpagentBedside *framed = NULL;
    if (getenv("BEDSIDE")) {
        if (sscanf(getenv("BEDSIDE"), "%ux%u", &bed_w, &bed_h) != 2) return 2;
        framed = opagent_bedside_place(state.kind, &stage, &pet);
        if (!framed) { fprintf(stderr, "no screen saver framing for kind %u\n", state.kind); return 2; }
        later = stage;
    }
    size_t size = (size_t)w * h * 4;
    uint8_t *rgba = malloc(size);
    FILE *film = getenv("FRAMES") ? fopen(argv[1], "wb") : NULL;
    OpagentScene *scene = opagent_scene_create(7, number[1]);
    opagent_scene_set_state(scene, &state);
    opagent_scene_set_offscreen(scene, w, h);
    opagent_scene_set_quality(scene, 1.0f, 60);
    const char *view = getenv("VOYAGE_VIEW");
    if (view && !strcmp(view, "seat")) opagent_scene_set_voyage_view(scene, 1);
    opagent_scene_set_panels(scene, panels, panel_count);
    opagent_scene_set_stage(scene, &stage);
    const char *air = getenv("AMBIENCE");
    if (air && *air) {
        OpagentAmbience a = { 0 };
        if (sscanf(air, "%f,%f,%f,%f,%f,%f,%u,%x,%u", &a.rain, &a.snow, &a.cloud, &a.fog, &a.sun, &a.wind, &a.playing,
                &a.colour, &a.indoors) < 6) return 2;
        opagent_scene_set_ambience(scene, &a);
    }
    if (him) opagent_scene_set_pet(scene, &pet);
    // AMBIENCE_THEN=rain,snow,cloud,fog,sun,wind,playing,rrggbb,left[;...]: the weather or the music changes with `left`
    // seconds to go, to film it coming and going.
    struct { OpagentAmbience to; float left; } airs[4];
    uint32_t changes = 0;
    for (const char *at = getenv("AMBIENCE_THEN"); at && changes < 4;) {
        OpagentAmbience a = { 0 };
        if (sscanf(at, "%f,%f,%f,%f,%f,%f,%u,%x,%f", &a.rain, &a.snow, &a.cloud, &a.fog, &a.sun, &a.wind, &a.playing,
                &a.colour, &airs[changes].left) != 9) return 2;
        airs[changes++].to = a;
        at = strchr(at, ';');
        if (at) at++;
    }

    uint64_t now = 1000000000ull;
    double begun = ms_now();
    uint32_t answer = opagent_scene_tick(scene, now);
    double first = ms_now() - begun;
    // PREPARE=1: after the first picture, the app's idle step to its end, so that what follows is drawn with what it
    // makes, the pet's cheaper pipeline and Inside's quiet one (tools/adreno.py).
    if (getenv("PREPARE") && answer == SCENE_DREW)
        while (opagent_scene_prepare(scene)) {}
    uint32_t frames = 0;
    begun = ms_now();
    while (answer == SCENE_DREW && (float)frames < seconds * 60.0f) {
        now += 16666667ull;
        if (touch && frames == (uint32_t)((seconds - touch_left) * 60.0f)) opagent_scene_touch(scene, touch_x, touch_y);
        if (then_left >= 0.0f && frames == (uint32_t)((seconds - then_left) * 60.0f)) {
            stage.digits = then_digits;
            opagent_scene_set_stage(scene, &stage);
        }
        float rest_left;
        char rest_digits[8];
        if (getenv("REST") && sscanf(getenv("REST"), "%f,%7s", &rest_left, rest_digits) == 2
            && frames == (uint32_t)((seconds - rest_left) * 60.0f)) {
            opagent_scene_pause(scene);
            now += 3600000000000ull;
            opagent_scene_resume(scene);
            stage.digits = digits_of(rest_digits);
            opagent_scene_set_stage(scene, &stage);
        }
        if (later_left >= 0.0f && frames == (uint32_t)((seconds - later_left) * 60.0f)) opagent_scene_set_stage(scene, &later);
        if (him && tap && frames == (uint32_t)((seconds - tap_left) * 60.0f)) {
            pet.touches++;
            opagent_scene_set_pet(scene, &pet);
        }
        // PET_THEN_SUIT=k,left: the suit is wished `k` high with `left` seconds to go, to see him get in or out.
        float then_suit, suit_left;
        if (him && getenv("PET_THEN_SUIT") && sscanf(getenv("PET_THEN_SUIT"), "%f,%f", &then_suit, &suit_left) == 2
            && frames == (uint32_t)((seconds - suit_left) * 60.0f)) {
            pet.suit = then_suit;
            opagent_scene_set_pet(scene, &pet);
        }
        for (uint32_t i = 0; i < moves; i++) {
            if (frames != (uint32_t)((seconds - to[i].left) * 60.0f + 0.5f)) continue;
            state.kind = to[i].kind;
            opagent_scene_set_state(scene, &state);
        }
        char line[512];
        if (toys && fgets(line, sizeof(line), toys)) {
            toy_of(line, pet.toy);
            opagent_scene_set_pet(scene, &pet);
            opagent_scene_stir(scene);
        }

        for (uint32_t i = 0; i < changes; i++)
            if (frames == (uint32_t)((seconds - airs[i].left) * 60.0f + 0.5f)) opagent_scene_set_ambience(scene, &airs[i].to);
        if (film && opagent_scene_read(scene, rgba, size)) fwrite(rgba, 1, size, film);
        answer = opagent_scene_tick(scene, now);
        if (answer == SCENE_DREW) frames++;
    }
    // A still picture rests after one frame: the change of `then` has to bring another.
    if (then_left >= 0.0f && stage.digits != then_digits && answer != SCENE_DREW) {
        stage.digits = then_digits;
        opagent_scene_set_stage(scene, &stage);
        answer = opagent_scene_tick(scene, now += 16666667ull);
        printf("still picture changed: answer %u\n", answer);
    }
    uint32_t turns = switches ? (uint32_t)strtoul(switches, NULL, 10) * 2u : 0u;
    for (uint32_t i = 0; i < turns; i++) {
        state.kind ^= 1u;
        opagent_scene_set_state(scene, &state);
        now += 16666667ull;
        answer = opagent_scene_tick(scene, now);
        OpagentSceneStats at;
        opagent_scene_stats(scene, &at);
        printf("kind %u: answer %u, %llu bytes on the GPU\n", state.kind, answer, (unsigned long long)at.gpu_bytes);
    }
    double each = frames ? (ms_now() - begun) / frames : 0.0;
    OpagentSceneStats stats;
    opagent_scene_stats(scene, &stats);
    bool ok = film ? fclose(film) == 0
        : rgba && opagent_scene_read(scene, rgba, size) && !framed && write_png(argv[1], rgba, w, h);
    if (!film && framed && rgba) {
        uint8_t *to = malloc((size_t)bed_w * bed_h * 4);
        ok = to && opagent_bedside_compose(framed, rgba, (int)w, (int)h, to, (int)bed_w, (int)bed_h)
            && write_png(argv[1], to, bed_w, bed_h);
        free(to);
    }
    printf("%s: %s, %ux%u, %u triangles, %llu frames, first %.0f ms, then %.1f ms each, %.1f MB, %u recoveries, last answer %u\n",
        ok ? argv[1] : "FAILED", stats.device, stats.width, stats.height, stats.triangles,
        (unsigned long long)stats.frames, first, each, (double)stats.gpu_bytes / 1e6, stats.recoveries, answer);
    free(rgba);
    opagent_scene_destroy(scene);
    return ok ? 0 : 1;
}
