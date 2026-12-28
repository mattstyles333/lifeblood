// The scene as the launcher sees it: one lock, the window, and what to do when drawing fails.
#ifndef _DEFAULT_SOURCE
#define _DEFAULT_SOURCE // localtime_r, tm_gmtoff
#endif
#include "mech.h"

#include <dlfcn.h>
#include <math.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define TRIES 5u                    // failures in a row before giving up on a surface
#define RETRY_NS 250000000ull       // longer after each one
#define COVER_NS 700000000ull       // under a full panel with nothing new for this long, the picture on show is kept

// What the launcher asked for since the last tick. It has its own lock, never held while drawing, so moving a finger
// never waits for the GPU.
// The render scale, where the GPU keeps time: each kind has its own. A step down needs both: the GPU takes long, and
// frames are in fact missed. A step up needs nearly all of a window of fast frames to fit a swipe at the larger scale.
#define SCALE_MOST 0.75f
#define SCALE_LEAST 0.5f
#define SCALE_STEP 0.125f
#define JUDGED 60u                     // frames a step down is judged over
#define LATE_OF_JUDGED 10u             // this many of them near the budget or past it
#define MISSED_OF_JUDGED 6u            // and this many of them 1.4 frames or more behind the one before
#define AWAY_NS 250000000ull           // a longer gap between two pictures is a rest or a cover, not a missed frame
#define FALLEN 0.81                    // two steps down take at least this off the time (a tenth each), if pixels cost it
#define ROOMY 600u                     // frames a step up is judged over, all at 60 a second or faster: a slow pace
#define ROOMY_SHORT (ROOMY / 20u)      // lets the GPU's clock down. This many of them may lack room
#define ROOM 0.8                       // of a swipe's budget the larger scale may take
#define WARM_NS 1000000000ull          // not judged: the first pictures after a rest, a cover or a load,
#define RISE_NS 250000000ull           // and after a slow pace turns fast, while the clock is still low
#define SWIPE_NS 8333333.0             // a step up has to fit a swipe, at 120 a second
#define BLOCKED_NS 300000000000ull     // two steps down that changed nothing are not tried again for this long, then twice
#define HELD_NS 600000000000ull        // no step up this long after any step; twice as long each time one has failed
#define SETTLED_NS 500000000ull        // the targets are made anew only once nothing has moved for this long

typedef struct Govern {
    float scale;                // wanted; 0 while it is the first
    uint32_t frames, late, missed;
    uint32_t judged, one, most; // of the window for a step up: its frames, those with room for one step and for all
    uint64_t seen_ns, warm_ns;  // the last picture judged, and none is before `warm_ns`
    uint32_t pace;              // the frame limit the stretch is at
    uint64_t sum_ns;            // of the stretch's frames
    uint64_t blocked_ns, wait_ns;
    // The check on two steps down: what a frame took before the first, at which limit, and since the second.
    uint32_t before_ns, before_pace, since;
    uint64_t since_ns, floor_ns, floor_wait_ns; // no step down before `floor_ns`
    bool rose;                  // the last step was up,
    float from;                 // from this scale,
    uint64_t rose_ns;           // then
    // What is reported: numbers only.
    uint32_t rest_ns, move_ns, shown_permille, first_ms, steps, room_permille;
    uint64_t drawn, spent_ns;   // pictures made and GPU time taken, since create
} Govern;

typedef struct Wishes {
    pthread_mutex_t lock;
    OpagentSceneState state;
    OpagentPanel panels[SCENE_PANELS];
    uint32_t panel_count;
    OpagentStage stage;
    bool has_stage;
    OpagentAmbience ambience;
    bool has_ambience;
    bool has_state, has_touch, has_aim, rest, paused;
    float touch_x, touch_y;
    OpagentPet pet;
    bool has_pet, has_stir;
    float scale;
    uint32_t fps;
} Wishes;

struct OpagentScene {
    Wishes wishes;
    atomic_uint voyage_view; // 1: from the pilot's seat
    bool seated;             // and its art is up
    bool view_told;          // the view the last tick took
    bool seat_lost;          // its art did not load; asked again only after the view is chosen again
    pthread_mutex_t lock;
    atomic_uint callers;    // waiting for the lock, other than tick
    SceneWorld world;
    Gpu gpu;
    void *window;       // our reference, or NULL
    bool offscreen;     // draw to memory; never with a window
    bool paused;
    bool fits;          // the targets match the window, the size and the scale
    bool lost;          // gave up until the next surface
    uint32_t width, height, fps, seed;
    OpagentPanel panels[SCENE_PANELS];
    uint32_t panel_count;
    float scale;
    uint32_t failures;  // in a row
    uint32_t busy;      // ticks in a row without a display buffer
    uint64_t retry_ns;
    OpagentSceneStats stats;
    char cache_path[512]; // for pipelines; empty for none
    OpagentStage stage;    // as last told
    OpagentPet pet;
    bool has_pet, rig_open;
    float pet_alpha;      // he fades in once what draws him is built
    uint32_t pet_on;      // the kind in the rig: the one wished for takes over once this one has faded out
    uint64_t pet_ns;      // when he last moved
    float pet_feet, pet_tall, pet_head; // where he last stood, and his room there: he fades out with those
    float stage_room, stage_x, stage_feet, stage_tall; // for a stage: eased 0..1 while he has a place, and the last one
    uint64_t room_ns;
    float suit_in;        // 0 out of the suit .. 1 shut in it
    float pet_x, pet_vx;   // where he is across, on its way to where he is wished
    float suit_k; // the suit\'s height as last wished, in his `tall`s
    bool pet_rained; // it has rained on him where he stands
    uint32_t pet_failures; // his own, not the scene's: at PET_TRIES he is left out until a new surface or choice
    bool pet_drawn;        // the last picture made had him in it
    bool owed;             // a still went without him after a trap: it is to be made once more
    bool stirred;          // a finger, a page or a panel has moved since the last picture
    uint64_t moved_ns;     // when it last had
    bool news;             // something other than the hand has changed since the last picture
    float kept_paper;      // `flat.spare[0]` of the kept picture
    float kept_ground[3];  // and its `flat.ground`
    uint64_t news_ns;      // when something last did
    Govern govern[SCENE_KINDS];
    uint64_t drew_ns;      // the vsync of the last picture, and the frame limit then
    uint32_t drew_fps;
    uint64_t asked_ns;     // since when `asked` has had no picture yet
    uint32_t asked;
    _Alignas(16) uint8_t rig[PET_RIG];
};

// A mutex is not fair: a render thread that ticks back to back could keep the UI thread waiting for ever. So tick stands
// back while anyone else is waiting.
atomic_uint scene_hurry; // every scene's: the thread that waits says so before it can ask for the lock

void scene_host_hurry(uint32_t on) {
    atomic_store(&scene_hurry, on != 0); // a flag, so a "no" whose "yes" never arrived does nothing
}

static void enter(OpagentScene *s) {
    atomic_fetch_add(&s->callers, 1);
    pthread_mutex_lock(&s->lock);
    atomic_fetch_sub(&s->callers, 1);
}

#ifdef __ANDROID__
// libandroid by name, not by linking: the link flags are shared with the desk build.
static void hold_window(void *window, bool hold) {
    static const char *const names[] = { "ANativeWindow_release", "ANativeWindow_acquire" };
    void *library = dlopen("libandroid.so", RTLD_NOW | RTLD_LOCAL);
    void *found = library ? dlsym(library, names[hold]) : NULL;
    void (*call)(void *);
    memcpy(&call, &found, sizeof(call));
    if (call) call(window);
    if (library) dlclose(library);
}
#else
static void hold_window(void *window, bool hold) { (void)window; (void)hold; }
#endif

static bool visible(const OpagentScene *s) {
    return (s->window != NULL || s->offscreen) && !s->paused && !s->lost && s->width != 0 && s->height != 0;
}

// What of his couldn't be built goes, and the scene carries on.
static void pet_failed(OpagentScene *s) {
    s->pet_failures++;
    s->pet_alpha = 0.0f;
    s->rig_open = false;
    if (s->gpu.device) pet_close(&s->gpu);
}

static uint32_t give_up(OpagentScene *s) {
    gpu_close(&s->gpu);
    s->fits = false;
    s->lost = true;
    return SCENE_LOST;
}

// Drops what broke and says when to try again.
static uint32_t recover(OpagentScene *s, Outcome what, uint64_t now_ns) {
    s->fits = false;
    if (what == BUSY) {
        s->fits = true;
        // A display that takes nothing is probably not showing us: ask less and less often, but don't give up.
        if (++s->busy > 3) s->retry_ns = now_ns + RETRY_NS * (s->busy < 8 ? s->busy - 3 : 4);
        return SCENE_WAIT;
    }
    s->failures++;
    if (what != OUTDATED) s->stats.recoveries++;
    if (what == NO_SURFACE) targets_close(&s->gpu, false);
    if (what == NO_DEVICE) {
        // With him in it he may be the reason; the themes' own count can't tell, as frames without him come between.
        if (s->pet_drawn) s->pet_failures++;
        s->pet_drawn = false;
        gpu_close(&s->gpu);
    }
    if (s->failures >= TRIES) return give_up(s);
    // An outdated swapchain is part of turning the phone; once is no reason to wait.
    s->retry_ns = what == OUTDATED && s->failures == 1 ? 0 : now_ns + RETRY_NS * s->failures;
    return SCENE_WAIT;
}

static bool shows(const Picture *p, uint32_t kind) { return p->hand.to == kind || p->hand.from == kind; }

// The hand-over and the panels in the pixels of this picture. Panels that can't be seen are left out.
static void fill_flat(const OpagentScene *s, Picture *p, VkExtent2D size) {
    const float w = (float)size.width, h = (float)size.height;
    p->flat.pixels[0] = w;
    p->flat.pixels[1] = h;
    p->flat.from[0] = p->hand.x;
    p->flat.from[1] = p->hand.y;
    p->flat.progress = p->hand.progress;
    for (uint32_t i = 0; i < s->panel_count; i++) {
        const OpagentPanel *from = &s->panels[i];
        const float left = from->x * w, top = from->y * h, width = from->w * w, height = from->h * h;
        // Written so that NaN is left out too.
        if (!(from->strength > 0.0f && width > 0.0f && height > 0.0f && left < w && top < h && left + width > 0.0f
                && top + height > 0.0f && width < 16.0f * w && height < 16.0f * h)) continue;
        const float most = 0.5f * (width < height ? width : height), corner = from->corner * w;
        uint32_t at = p->panels++;
        p->flat.panels[at].left = left;
        p->flat.panels[at].top = top;
        p->flat.panels[at].width = width;
        p->flat.panels[at].height = height;
        p->flat.panels[at].corner = corner > 0.0f ? (corner < most ? corner : most) : 0.0f;
        p->flat.panels[at].strength = from->strength < 1.0f ? from->strength : 1.0f;
    }
}

// How light a scene's picture is, 0 to 1: only Strand's and Workshop's frames say any.
static float paper_of(const Picture *p, uint32_t kind) {
    return kind >= SCENE_STRAND && kind < SCENE_KINDS ? fminf((float)p->stage[kind - SCENE_STRAND].paper / 1000.0f, 1.0f) : 0.0f;
}

// For the panels: the paper and its colour, mixed along a hand-over. The colour counts only as far as its side is
// paper. A kept picture keeps the ones it was drawn with.
static void mix_paper(const OpagentScene *s, Picture *p) {
    const uint32_t kinds[2] = { p->hand.from == SCENE_NONE ? p->hand.to : p->hand.from, p->hand.to };
    float paper[2], sum[3] = { 0.0f, 0.0f, 0.0f };
    for (uint32_t side = 0; side < 2; side++) {
        const bool still = side == 0 && p->hand.from == SCENE_STILL;
        paper[side] = still ? s->kept_paper : paper_of(p, kinds[side]);
        const float share = side ? p->hand.progress : 1.0f - p->hand.progress;
        if (!(paper[side] > 0.0f)) continue;
        const float *ground = still ? s->kept_ground : p->stage[kinds[side] - SCENE_STRAND].ground;
        for (uint32_t i = 0; i < 3; i++) sum[i] += ground[i] * paper[side] * share;
    }
    const float mixed = paper[0] + (paper[1] - paper[0]) * p->hand.progress;
    p->flat.spare[0] = mixed;
    for (uint32_t i = 0; i < 3; i++) p->flat.ground[i] = mixed > 0.0f ? sum[i] / mixed : 0.0f;
}

#define PET_FADE_S 0.4f
#define PET_LEAVE_S 0.2f
#define PET_ROOM_S 0.6f
#define PET_PLACE_S 0.12f
#define PET_TRIES 3u // fewer than TRIES: he gives up before the scene would
#define PET_STILL_NS 1000000000ull // nothing has moved for this long: a shader may be compiled
// His box around his feet, in half widths of him: wide enough for the umbrella, the snow and his likeness in the floor.
#define PET_LEFT 2.1f
#define PET_UP 3.4f
#define PET_UP_RAIN 3.95f // over the umbrella's top at full size
#define PET_HEAD_MOST 1.70f // the most room over his feet, in his heights: PET_UP less `pet_fit`'s step down
#define PET_RAIN 1u        // `OpagentPet.weather` (../pet.blood)
#define PET_DOWN 0.6f
#define PET_HIGH 1.9f    // his body's height in the same units (`pet_view`)
#define PET_SPRING 7.0f  // the pull to a new place across, radians a second; damped so he does not overshoot
#define GROUND_UP 0.45f  // his ground starts this far above his feet, and runs to the bottom of the window
#define CHEAP_SCALE 0.75f
#define SUIT_S 1.3f        // getting in or out of the suit
#define PET_KINDS 1u     // only Bloody: any other number draws nothing
// Half of each in `PET_HIGH`'s units, dry and in rain (the umbrella is held out to one side): the nearest the middle
// comes to an edge.
static const float PET_HALF[2][PET_KINDS] = { { 1.25f }, { 1.55f } };
#define SIGNAL_RIDE 0.015f // the most Signal's wave lifts him (../pet_light.blood)

// A frame of him for `box` alone: `feet` is where they are in the picture, in pixels from its top left.
static bool pose(const OpagentScene *s, uint32_t kind, VkRect2D box, float feet_x, float feet_y, float tall, float head,
    PetFrame *out) {
    const float w = (float)box.extent.width, h = (float)box.extent.height;
    const PetPlace place = { (feet_x - (float)box.offset.x) / w, (feet_y - (float)box.offset.y) / h, tall / h, w / h,
        head / h };
    const OpagentSceneState *st = &s->world.state;
    const PetTheme theme = { st->sky, st->horizon, st->ground, st->accent, st->theme_strength };
    if (scene_world_pet_frame(s->rig, &place, kind, st->time_of_day, &theme, out) == 0) return false;
    if (s->stage.night == STAGE_BEDSIDE) scene_world_bedside_pet(kind, out);
    if (s->seated && kind == SCENE_VOYAGE) scene_world_seat_pet(out);
    return true;
}

// The end of `PetBlock` (../shaders/pet.glsl): the offset and squash, the stretch and held point, the limbs' lag.
static void toy_into(const OpagentPet *pet, PetFrame *f) {
    const float *t = pet->toy;
    const float end[12] = { t[0], t[1], t[2], t[7], t[3], t[4], t[5], t[6], t[8], t[9] };
    memcpy(f->block + PET_BLOCK - sizeof(end), end, sizeof(end));
}

// He is asked for, there is room for him, and he has not failed too often.
static bool pet_wanted(const OpagentScene *s) {
    const OpagentPet *pet = &s->pet;
    return s->has_pet && pet->kind < PET_KINDS && s->pet_failures < PET_TRIES && pet->shown && pet->tall > 0.01f && pet->tall < 0.5f
        && pet->feet > 0.0f && pet->feet < 1.0f;
}

// Where he is wished across the window: the middle unless said, and never so far out that part of him leaves it.
static float pet_across(const OpagentPet *pet, VkExtent2D size) {
    const float x = pet->x > 0.0f && pet->x <= 1.0f ? pet->x : 0.5f;
    const float edge = fminf(0.5f, PET_HALF[pet->weather == PET_RAIN][pet->kind < PET_KINDS ? pet->kind : 0] / PET_HIGH * pet->tall * (float)size.height / (float)size.width);
    return fminf(fmaxf(x, edge), 1.0f - edge);
}

// His own code trapped: that counts against him, and the themes go on without him.
static bool undress(OpagentScene *s, Picture *p) {
    pet_failed(s);
    p->pet = (PetShot){ 0 };
    s->owed = s->world.state.calm; // a moving picture tries again by itself
    return true;
}

// A stage makes room for him and takes it back gently: told to hide, the place he had is kept while the room closes.
static void make_room(OpagentScene *s, uint64_t now_ns) {
    const bool here = pet_wanted(s), still = s->pet.calm || s->world.state.calm || !s->room_ns;
    const float dt = s->room_ns && now_ns > s->room_ns ? (float)(now_ns - s->room_ns) * 1e-9f : 0.0f;
    const float step = still ? 1.0f : fminf(dt, 0.05f) / PET_ROOM_S;
    s->room_ns = now_ns;
    // While some room is still open his place eases to the new one, also when he is shown again as he fades.
    const float near = still || s->stage_room <= 0.0f ? 1.0f : 1.0f - expf(-fminf(dt, 0.05f) / PET_PLACE_S);
    s->stage_room = here ? fminf(s->stage_room + step, 1.0f) : fmaxf(s->stage_room - step, 0.0f);
    if (!here) return;
    s->stage_x += (s->pet_x - s->stage_x) * near;
    s->stage_feet += (s->pet.feet - s->stage_feet) * near;
    s->stage_tall += (s->pet.tall - s->stage_tall) * near;
}

#define SUIT_TALL 3.75f  // the suit's height, feet to chimneys, in its units
#define SUIT_MOST 5.0f   // the most pet heights it may be asked to stand
#define SUIT_HALF 2.7f  // the suit's box about its feet, in its units
#define SUIT_UP 4.45f
#define SUIT_DOWN 0.6f
#define SUIT_PET 0.575f   // the pet's size in the porthole, in the suit's units for one of his own

static float ease(float t) {
    t = t < 0.0f ? 0.0f : t > 1.0f ? 1.0f : t;
    return t * t * (3.0f - 2.0f * t);
}

// The suit about him: its own box, its pose and light, and the pet's frame in the porthole. `tall`, `feet_x` and
// `feet_y` are where the pet alone would stand, in pixels.
static bool dress_suit(OpagentScene *s, uint32_t kind, PetShot *shot, float tall, float feet_x, float feet_y, float head,
    VkExtent2D size) {
    const float w = (float)size.width, h = (float)size.height;
    const bool page = s->pet_head > 0.0f;
    const uint32_t pose_of = page ? MECH_STAND : kind == SCENE_STRAND ? MECH_WALK : kind == SCENE_WORLD ? MECH_SIT
        : kind == SCENE_CAST ? MECH_HOLD : MECH_STAND;
    const float left = pose_of == MECH_WALK ? 2.05f : 1.95f, right = pose_of == MECH_WALK ? 2.55f : 1.95f;
    // As large as the window and the room over his feet allow.
    float su = tall * s->suit_k / SUIT_TALL;
    su = fminf(su, 0.97f * w / (left + right));
    su = fminf(su, (feet_y - 0.03f * h) / 3.95f);
    feet_x = fminf(fmaxf(feet_x, left * su), w - right * su);
    const VkRect2D box = { { (int32_t)(feet_x - SUIT_HALF * su), (int32_t)(feet_y - SUIT_UP * su) },
        { (uint32_t)(2.0f * SUIT_HALF * su) + 1u, (uint32_t)((SUIT_UP + SUIT_DOWN) * su) + 1u } };
    shot->box[kind] = box;
    MechShot *m = &shot->mech[kind];
    MechBlock *b = &m->block;
    const float bw = (float)box.extent.width, bh = (float)box.extent.height;
    b->view[0] = 2.0f * (feet_x - (float)box.offset.x) / bw - 1.0f;
    b->view[1] = 1.0f - 2.0f * (feet_y - (float)box.offset.y) / bh;
    b->view[2] = 2.0f * su / bw;
    b->view[3] = 2.0f * su / bh;
    // Where he stands and his light are read from his own frame (`PetFrame`): the yaw at 80, the light at 96.
    const uint8_t *his = shot->him[kind].block;
    memcpy(b->pose, his + 80, sizeof(b->pose));
    memcpy(b->light, his + 96, sizeof(b->light));
    const float yaw = 0.55f * atan2f(b->pose[1], b->pose[0]);
    b->pose[0] = cosf(yaw);
    b->pose[1] = sinf(yaw);
    const MechWish wish = { b->pose[3], s->suit_in, pose_of, s->pet.calm || s->world.state.calm,
        s->pet.state == 1u, true };
    MechPose posed;
    mech_pose(&wish, &posed);
    memcpy(b->bones, posed.bones, sizeof(b->bones));
    // His colour, linear, for his arms.
    static const float SKIN[3] = { 0.50f, 0.012f, 0.010f };
    b->misc[0] = posed.lamp;
    memcpy(&b->misc[1], SKIN, sizeof(SKIN));
    m->outside = s->suit_in < 0.45f;
    // The pet's feet in the porthole, seen through the suit's lens (../shaders/mech.vert).
    const float c = cosf(posed.lean), n = sinf(posed.lean);
    const float py = 1.73f - 0.9f, z = 1.12f;
    const float qx = -n * py, qy = 0.9f + c * py + posed.lift;
    const float rx = b->pose[0] * qx + b->pose[1] * z, rz = b->pose[0] * z - b->pose[1] * qx;
    const float up = qy * 0.9928f - rz * 0.1197f, scale = 30.0f / (30.0f - (qy * 0.1197f + rz * 0.9928f));
    const float in = ease(s->suit_in / 0.55f);
    const float x = feet_x + rx * su * scale, y = feet_y - up * su * scale;
    const float hop = sinf(3.1415927f * in) * 0.9f * su;
    const float at_x = feet_x + (x - feet_x) * in, at_y = feet_y + (y - feet_y) * in - hop;
    const float his_tall = tall + (PET_HIGH * SUIT_PET * su * scale - tall) * in;
    return pose(s, kind, box, at_x, at_y, his_tall, head, &m->inner);
}

// Moves him on and puts him into the scenes on show. A scene whose pet isn't built yet goes without him for now.
static bool dress(OpagentScene *s, Picture *p, VkExtent2D size, float aspect, uint64_t now_ns) {
    const OpagentPet *pet = &s->pet;
    if (s->stirred) {
        s->stirred = false;
        s->moved_ns = now_ns;
    }
    const bool still = now_ns - s->moved_ns >= PET_STILL_NS;
    const bool here = pet_wanted(s);
    s->gpu.pet.roams = s->has_pet && pet->roams;
    // Out of sight, or in a still, he is simply where he is wished.
    const float across = pet_across(pet, size);
    if (s->pet_alpha <= 0.0f || pet->calm || s->world.state.calm || s->offscreen) {
        s->pet_x = across;
        s->pet_vx = 0.0f;
    }
    p->pet.roams = here && pet->roams;
    // No room any more: he fades out where he stood, but not from a still picture.
    const bool leaving = !here && s->has_pet && s->pet_failures < PET_TRIES && s->pet_alpha > 0.0f && !pet->calm
        && !s->world.state.calm;
    if (!here && !leaving) {
        s->pet_alpha = 0.0f;
        s->pet_ns = 0;
        return true;
    }
    PetInput input = { pet->state, pet->weather, pet->hat, pet->calm || s->world.state.calm, pet->touches, pet->busy,
        pet->look_x, pet->look_y, 0, pet->feel };
    const float dt = s->pet_ns && now_ns > s->pet_ns ? (float)(now_ns - s->pet_ns) * 1e-9f : 0.0f;
    s->pet_ns = now_ns;
    // Another pet: the one on show fades out in the same pose, then the new one is posed and fades in. A still picture
    // changes at once, as does one that isn't showing yet. All pets are drawn by the same pipeline and buffers, so
    // nothing is built or let go for this.
    const bool changing = here && s->rig_open && s->pet_on != pet->kind && s->pet_alpha > 0.0f && !pet->calm
        && !s->world.state.calm && !s->offscreen;
    if (!changing && !leaving && s->pet_on != pet->kind && pet->kind < PET_KINDS) {
        s->pet_on = pet->kind;
        s->rig_open = false;
        s->pet_alpha = 0.0f;
    }
    input.kind = s->pet_on;
    if (pet->toy[0] > 0.0f) { input.look_x = pet->toy[10]; input.look_y = pet->toy[11]; }
    // Into the suit or out of it; a still picture just changes.
    const float wanted = !here ? s->suit_in : s->pet.suit > 0.0f ? 1.0f : 0.0f;
    if (here && s->pet.suit > 0.0f) s->suit_k = fminf(s->pet.suit, SUIT_MOST); // kept while he climbs out
    if (s->pet_alpha <= 0.0f || pet->calm || s->world.state.calm || (s->offscreen && !s->rig_open)) s->suit_in = wanted;
    else if (s->suit_in < wanted) s->suit_in = fminf(s->suit_in + fminf(dt, 0.05f) / SUIT_S, 1.0f);
    else if (s->suit_in > wanted) s->suit_in = fmaxf(s->suit_in - fminf(dt, 0.05f) / SUIT_S, 0.0f);
    if (s->suit_in > 0.45f) { // in the porthole he wears nothing and works no desk: only sleep and an ask show
        input.weather = 0;
        input.hat = 0;
        input.busy = 0.0f;
        input.feel = 0;
        if (input.state != 1u && input.state != 3u) input.state = 0;
    }
    if (!s->rig_open) {
        if (!scene_world_pet_open(s->rig, &input)) return undress(s, p);
        s->rig_open = true;
    } else scene_world_pet_step(s->rig, &input, dt);

    const uint32_t shown[] = { p->hand.to, p->hand.from };
    bool any = false;
    for (uint32_t i = 0; i < 2; i++) {
        const uint32_t kind = shown[i];
        if (kind >= SCENE_KINDS) continue;
        // A still picture or a desk has no later frame for him to turn up in: all at once (a phone's still has had it
        // built a tick at a time, in `draw`). Otherwise one piece a frame while nothing
        // moves, as `prepare` does, which also brings him back after a lost device.
        int built = 0;
        if (s->world.state.calm || s->offscreen) {
            while ((built = pet_piece(&s->gpu, kind)) > 0) {}
        } else if (still && !pet_ready(&s->gpu, kind)) built = pet_piece(&s->gpu, kind);
        if (built == PET_NO_PASS) return false;
        if (built < 0) return undress(s, p);
        if (!pet_ready(&s->gpu, kind)) continue;
        p->pet.on[kind] = any = true;
    }
    if (!any) { // none of him is built here, so he fades in again once he is
        s->pet_alpha = 0.0f;
        return true;
    }
    const float passed = dt < 0.05f ? dt : 0.05f;
    // Pet page: given another place while showing (Home's and his page's), he fades out where he was and in at the new one.
    const bool moving = here && s->pet_alpha > 0.0f && !pet->calm && !s->world.state.calm && !s->offscreen
        && (fabsf(pet->feet - s->pet_feet) > 0.15f || fabsf(pet->tall - s->pet_tall) > 0.02f);
    const bool entered = s->pet_alpha <= 0.0f;
    if (leaving || changing || moving) {
        s->pet_alpha -= passed / PET_LEAVE_S;
        if (s->pet_alpha <= 0.0f) {
            s->pet_alpha = 0.0f;
            p->pet = (PetShot){ 0 };
            return true;
        }
    } else {
        s->pet_alpha = s->world.state.calm ? 1.0f : s->pet_alpha + passed / PET_FADE_S;
        if (s->pet_alpha > 1.0f) s->pet_alpha = 1.0f;
        s->pet_feet = pet->feet;
        s->pet_tall = pet->tall;
        s->pet_head = pet->head;
        if (here) { // one who is leaving fades where he stands
            s->pet_vx += (PET_SPRING * PET_SPRING * (across - s->pet_x) - 2.0f * PET_SPRING * s->pet_vx) * passed;
            s->pet_x += s->pet_vx * passed;
        }
    }
    // The taller box for the umbrella, on Home only: on his page (`pet_head`) he is fitted under `PET_UP`. It is taken
    // only as he comes in, at rest or for a still, and kept until he has been gone: nothing is made again under a finger
    // or a coasting page. Without rain the box is as it was, to the pixel.
    if (entered) s->pet_rained = false;
    if (here && !changing && !moving && pet->weather == PET_RAIN && (entered || still || pet->calm || s->world.state.calm))
        s->pet_rained = true;
    const float up = s->pet_rained && s->pet_head <= 0.0f ? PET_UP_RAIN : PET_UP;
    p->pet.alpha = s->pet_alpha;
    p->pet.cheap = pet->cheap || s->scale < CHEAP_SCALE;
    p->pet.suit = s->suit_in > 0.0f;
    if (p->pet.suit && !mech_open(&s->gpu)) return undress(s, p);

    const float w = (float)size.width, h = (float)size.height;
    const float tall = s->pet_tall * h, unit = tall / PET_HIGH, feet_x = s->pet_x * w, feet_y = s->pet_feet * h;
    // However much room his page has, the fitted umbrella stays inside `PET_UP`.
    const float room = fminf(s->pet_head * h, PET_HEAD_MOST * tall);
    // Picked up, he may be anywhere in the window.
    const bool toyed = pet->toy[0] > 0.0f;
    p->pet.page = pet->roams && s->pet_head > 0.0f;
    for (uint32_t kind = 0; kind < SCENE_KINDS; kind++) {
        if (!p->pet.on[kind]) continue;
        VkRect2D box = { { (int32_t)(feet_x - PET_LEFT * unit), (int32_t)(feet_y - up * unit) },
            { (uint32_t)(2.0f * PET_LEFT * unit) + 1u, (uint32_t)((up + PET_DOWN) * unit) + 1u } };
        if (toyed) box = (VkRect2D){ { 0, 0 }, size };
        // In Signal the wave under him carries him.
        const float ride = kind == SCENE_SIGNAL ? scene_world_pet_ride(&s->world, aspect, s->pet_x, s->pet_feet) * h : 0.0f;
        p->pet.box[kind] = box;
        // The wave that carries him comes out of the room above him.
        float head = room;
        if (kind == SCENE_SIGNAL && head > 0.0f) head -= SIGNAL_RIDE * h;
        if (!pose(s, kind, box, feet_x, feet_y - ride, tall, head, &p->pet.him[kind])) return undress(s, p);
        if (toyed) toy_into(pet, &p->pet.him[kind]);
        if (p->pet.page) {
            const float page = 1.0f;
            memcpy(p->pet.him[kind].block + PET_BLOCK - 2 * sizeof(float), &page, sizeof(page));
        }
        if (p->pet.suit && !dress_suit(s, kind, &p->pet, tall, feet_x, feet_y - ride, head, size)) return undress(s, p);
    }
    if (p->pet.on[SCENE_LAND]) {
        int32_t top = (int32_t)(feet_y - GROUND_UP * unit);
        if (top < 0) top = 0; // never more of the window than there is
        p->pet.ground_box = (VkRect2D){ { 0, top }, { size.width, (uint32_t)((int32_t)size.height - top) } };
        if (!pose(s, SCENE_LAND, p->pet.ground_box, feet_x, feet_y, tall, room, &p->pet.ground))
            return undress(s, p);
    }
    return true;
}

// Days since 1970 and the second of the day, local time. A desk says its own with VOYAGE_AT=<local seconds>.
static void voyage_moment(OpagentScene *s, uint64_t now_ns) {
    const char *at = s->offscreen ? getenv("VOYAGE_AT") : NULL;
    double local;
    if (at) local = strtod(at, NULL) + (double)(now_ns - 1000000000ull) * 1e-9;
    else {
        struct timespec wall;
        struct tm broken;
        clock_gettime(CLOCK_REALTIME, &wall);
        localtime_r(&wall.tv_sec, &broken);
        local = (double)wall.tv_sec + (double)broken.tm_gmtoff + (double)wall.tv_nsec * 1e-9;
    }
    const uint32_t day = (uint32_t)(local / 86400.0);
    scene_world_voyage_moment(&s->world, day, (float)(local - (double)day * 86400.0));
}

// A softening panel over all of the window, but for a status bar's height at the top.
static bool covered(const OpagentScene *s) {
    for (uint32_t i = 0; i < s->panel_count; i++) {
        const OpagentPanel *p = &s->panels[i];
        if (p->x <= 0.01f && p->y <= 0.06f && p->x + p->w >= 0.99f && p->y + p->h >= 0.99f && p->strength >= 0.6f)
            return true;
    }
    return false;
}

static bool governed(const OpagentScene *s) { return !s->offscreen && s->gpu.queries; }

// One frame's time on the GPU, of the kind it drew, and whether the picture just made came late.
static void judge(OpagentScene *s, uint32_t kind, uint64_t ns, bool missed, uint64_t now_ns) {
    Govern *g = &s->govern[kind];
    uint32_t *mean = now_ns - s->moved_ns < SETTLED_NS ? &g->move_ns : &g->rest_ns;
    const uint32_t took = ns < 1000000000ull ? (uint32_t)ns : 1000000000u;
    *mean = *mean ? (uint32_t)((int64_t)*mean + ((int64_t)took - (int64_t)*mean) / 16) : took;
    g->spent_ns += took;
    const bool away = !g->seen_ns || now_ns - g->seen_ns >= AWAY_NS;
    g->seen_ns = now_ns;
    if (away) g->warm_ns = now_ns + WARM_NS;
    if (!governed(s) || s->world.state.calm || !s->fps) return; // running down to a rest says nothing of the scale
    const float scale = g->scale > 0.0f ? g->scale : SCALE_MOST;
    if (scale != s->scale) return; // a step is waiting for a still moment
    if (g->pace != s->fps) { // a stretch is at one frame limit
        if (g->pace < 60u && s->fps >= 60u && g->warm_ns < now_ns + RISE_NS) g->warm_ns = now_ns + RISE_NS;
        g->pace = s->fps;
        g->frames = g->late = g->missed = 0;
        g->sum_ns = 0;
    }
    if (now_ns < g->warm_ns) return;
    g->frames++;
    g->sum_ns += took;
    if (missed) g->missed++;
    if ((double)took > 0.9e9 / (double)s->fps) g->late++;
    // The window goes on over changes of pace and rests: a swipe is only a second long.
    if (s->fps >= 60u && scale < SCALE_MOST) {
        const double one = (double)((scale + SCALE_STEP) / scale), most = (double)(SCALE_MOST / scale);
        g->judged++;
        if ((double)took * one * one < ROOM * SWIPE_NS) g->one++;
        if ((double)took * most * most < ROOM * SWIPE_NS) g->most++;
    }
    const bool full = g->judged >= ROOMY;
    if (full) g->room_permille = g->one * 1000u / g->judged;
    const bool roomy = full && g->one >= ROOMY - ROOMY_SHORT;
    // Two steps down and a frame takes about as long: it isn't its pixels that cost, so it is sharp again for a good
    // while. Told apart at the frame limit of the first step only: the GPU's clock goes with the pace.
    bool back = false;
    if (g->before_ns && scale <= SCALE_LEAST && s->fps == g->before_pace) {
        g->since_ns += took;
        if (++g->since >= JUDGED) {
            back = (double)g->since_ns / (double)g->since > FALLEN * (double)g->before_ns;
            g->before_ns = 0;
        }
    }
    if (back) {
        g->floor_wait_ns = g->floor_wait_ns ? g->floor_wait_ns * 2 : BLOCKED_NS;
        g->floor_ns = now_ns + g->floor_wait_ns;
        g->blocked_ns = now_ns + HELD_NS;
        g->rose = false;
        g->scale = SCALE_MOST;
    } else if (g->late >= LATE_OF_JUDGED && g->missed >= MISSED_OF_JUDGED && scale > SCALE_LEAST && now_ns >= g->floor_ns) {
        const bool failed = g->rose && now_ns - g->rose_ns < HELD_NS; // a later step down is another matter
        if (failed) g->wait_ns = g->wait_ns ? g->wait_ns * 2 : HELD_NS * 2;
        g->blocked_ns = now_ns + (g->wait_ns ? g->wait_ns : HELD_NS);
        // A step up that fails soon goes all the way back, in one change.
        g->scale = failed ? g->from : scale - SCALE_STEP;
        g->rose = false;
        g->before_ns = 0;
        if (scale >= SCALE_MOST && g->scale == scale - SCALE_STEP) {
            g->before_ns = (uint32_t)(g->sum_ns / g->frames);
            g->before_pace = s->fps;
        }
        g->since = 0;
        g->since_ns = 0;
    } else if (roomy && now_ns >= g->blocked_ns) {
        // Straight to the sharpest that fits: one change of the picture, not two.
        g->rose = true;
        g->from = scale;
        g->rose_ns = now_ns;
        g->scale = g->most >= ROOMY - ROOMY_SHORT ? SCALE_MOST : scale + SCALE_STEP;
        g->blocked_ns = now_ns + HELD_NS;
        g->before_ns = 0;
    } else {
        if (full) g->judged = g->one = g->most = 0;
        if (g->frames >= JUDGED) {
            g->frames = g->late = g->missed = 0;
            g->sum_ns = 0;
        }
        return;
    }
    g->steps++;
    g->frames = g->late = g->missed = g->judged = g->one = g->most = 0;
    g->warm_ns = now_ns + WARM_NS; // the new targets' first pictures
    g->sum_ns = 0;
}

static Outcome draw(OpagentScene *s, uint64_t now_ns) {
    if (!s->gpu.device && !gpu_open(&s->gpu, s->offscreen, s->seed, s->cache_path)) return NO_DEVICE;
    const uint32_t on = s->world.hand.to;
    if (on < SCENE_KINDS && s->asked != on + 1) {
        s->asked = on + 1;
        s->asked_ns = now_ns;
    }
    // Making the targets anew takes a moment and loses the picture a hand-over leaves from: only when all is still.
    if (governed(s) && on < SCENE_KINDS && s->world.hand.from == SCENE_NONE && now_ns - s->moved_ns >= SETTLED_NS) {
        const float wanted = s->govern[on].scale > 0.0f ? s->govern[on].scale : SCALE_MOST;
        if (wanted != s->scale) {
            s->scale = wanted;
            s->fits = false;
        }
    }
    if (!s->fits) {
        Outcome o = targets_open(&s->gpu, s->window, s->width, s->height, s->scale);
        if (o != DREW) return o;
        s->fits = true;
        s->news = true; // nothing has been shown on these yet
    }
    // The picture a hand-over was leaving from can go with the window's size.
    if (s->world.hand.from == SCENE_STILL && !s->gpu.targets.kept && !scene_world_arrive(&s->world)) return NO_DEVICE;
    // A phone's still waits for him, one piece a tick, so that leaving Home never waits for all of him.
    if (s->world.state.calm && !s->offscreen && pet_wanted(s)) {
        const int built = pet_piece(&s->gpu, s->world.hand.to);
        if (built > 0) return BUILDING;
        if (built == PET_NO_PASS) return NO_DEVICE;
        if (built < 0) { // the retry waits for the next tick too
            pet_failed(s);
            return BUILDING;
        }
    }
    s->gpu.bedside = s->stage.night == STAGE_BEDSIDE;
    s->gpu.daylight = scene_world_stage_night(&s->world) == 0;
    stage_follow_light(&s->gpu);
    // All the frame lacks is made in this one tick, so that no vsync is waited out between its pieces: the pipelines side
    // by side, the meshes and art beside them. A surface going away waits for this tick, as it did for its longest piece.
    const uint32_t need[] = { s->world.hand.to, s->world.hand.from,
        s->panel_count || s->world.hand.from != SCENE_NONE ? SCENE_KINDS : SCENE_NONE }; // the last is FLAT
    s->gpu.now_ns = now_ns;
    for (uint32_t i = 0; i < 2; i++)
        if (need[i] >= SCENE_STRAND && need[i] < SCENE_KINDS) s->gpu.stages[need[i] - SCENE_STRAND].used_ns = now_ns;
    if (!gpu_passes(&s->gpu, need, 3)) return NO_DEVICE;
    // Stopped part way: the rest next time.
    if (gpu_hurried(&s->gpu)) return BUILDING;
    for (uint32_t i = 0; i < 3; i++)
        if (need[i] <= SCENE_KINDS && !s->gpu.passes[need[i]].whole) return BUILDING;
    // Under a full panel nothing of the scene is seen: once the picture under it is finished and nothing but the hand
    // has changed for a while, it stays as it is. World time stands meanwhile and goes on from there.
    if (s->news) {
        s->news = false;
        s->news_ns = now_ns;
    }
    if (!s->offscreen && !s->world.state.calm && s->world.hand.from == SCENE_NONE && now_ns - s->news_ns >= COVER_NS
            && covered(s)) return COVERED;
    VkExtent2D size = s->gpu.targets.extent;
    Picture picture = { .hand = s->world.hand };
    const uint32_t kind = picture.hand.to;
    if (kind >= SCENE_KINDS) return NO_DEVICE;
    float aspect = (float)s->width / (float)s->height; // the window's own, not the scaled one's, which is rounded
    if (shows(&picture, SCENE_SIGNAL)) {
        if (!scene_world_signal(&s->world, aspect, (float)size.height, &picture.signal)
            || picture.signal.pulse_count > SIGNAL_PULSES) return NO_DEVICE;
    }
    if (shows(&picture, SCENE_GLASS)) {
        if (!scene_world_glass(&s->world, aspect, (float)size.height, &picture.glass)) return NO_DEVICE;
    }
    if (shows(&picture, SCENE_LAND)) {
        if (!scene_world_frame(&s->world, aspect, &picture.land) || picture.land.first_row >= WORLD_ROWS - 1u) return NO_DEVICE;
    }
    fill_flat(s, &picture, size);
    // Voyage carries the pet in its ship: it says where they sit, in place of the interface's place.
    const OpagentPet told = s->pet;
    if (shows(&picture, SCENE_VOYAGE)) {
        voyage_moment(s, now_ns);
        // Without its art (no memory) the ship is seen from outside.
        const StageGpu *const voyage = &s->gpu.stages[SCENE_VOYAGE - SCENE_STRAND];
        const bool wanted = atomic_load(&s->voyage_view);
        if (!wanted) s->seat_lost = false;
        else if (voyage->ready && !s->seat_lost) s->seat_lost = !stage_seat(&s->gpu, true);
        const bool seated = wanted && voyage->seat.view != VK_NULL_HANDLE;
        if (!seated) stage_seat(&s->gpu, false);
        scene_world_voyage_view(&s->world, seated);
        s->seated = seated;
        float seat[4];
        if (kind == SCENE_VOYAGE && scene_world_voyage_seat(&s->world, size.width, size.height, seat)) {
            s->pet.x = s->pet_x = seat[0];
            s->pet.feet = s->pet_feet = seat[1];
            s->pet.tall = s->pet_tall = seat[2];
            s->pet.head = 0.0f;
            s->pet.weather = 0; // no umbrella under a canopy
            s->pet.suit = s->suit_in = 0.0f; // nor the metal suit
            s->pet_vx = 0.0f;
        }
    }
    // Clockwork stands them on a screw under the time: its own place and size.
    float stand[4];
    if (kind == SCENE_CLOCKWORK && scene_world_clockwork_seat(&s->world, size.width, size.height, stand)) {
        s->pet.x = s->pet_x = stand[0];
        s->pet.feet = s->pet_feet = stand[1];
        s->pet.tall = stand[2];
        s->pet.head = 0.0f;
        s->pet.weather = 0; // no umbrella inside a watch
        s->pet.suit = s->suit_in = 0.0f;
        s->pet_vx = 0.0f;
    }
    if (!dress(s, &picture, size, aspect, now_ns)) return NO_DEVICE;
    make_room(s, now_ns);
    // The sky's weather is the told one, umbrella or not.
    // The light he throws on a stage is under him while he is picked up, and smaller the higher he is.
    const bool up = s->pet.toy[0] > 0.0f && size.width;
    const float aside = up ? s->pet.toy[1] * s->pet.tall / 1.9f * (float)size.height / (float)size.width : 0.0f;
    const float less = up ? 1.0f / (1.0f + 0.45f * fmaxf(s->pet.toy[2], 0.0f)) : 1.0f;
    const StagePet on_stage = { s->pet.feet, s->pet.tall * less, s->has_pet && s->pet.shown, s->pet.kind, s->pet.state,
        told.weather, s->pet.busy, s->pet_x + aside, s->stage_room, s->stage_x + aside, s->stage_feet, s->stage_tall };
    for (uint32_t at = SCENE_STRAND; at < SCENE_KINDS; at++) {
        if (!shows(&picture, at)) continue;
        StageFrame *f = &picture.stage[at - SCENE_STRAND];
        const StagePet none = { 0 };
        if (!scene_world_stage_frame(&s->world, at, size.width, size.height, s->has_pet ? &on_stage : &none, f)
            || f->draws > STAGE_DRAWS) return NO_DEVICE;
        if (at == kind) picture.pet.alpha *= 1.0f - fminf((float)f->hides, 1000.0f) / 1000.0f;
    }
    s->pet = told;
    mix_paper(s, &picture);
    s->pet_drawn = false;
    for (uint32_t at = 0; at < SCENE_KINDS; at++) s->pet_drawn = s->pet_drawn || picture.pet.on[at];
    Outcome o = targets_draw(&s->gpu, &picture);
    if (o != DREW) return o;
    if (picture.hand.keep) { // only now is it the kept picture
        s->kept_paper = picture.flat.spare[0];
        memcpy(s->kept_ground, picture.flat.ground, sizeof(s->kept_ground));
    }
    // A vsync or more past its time, at the same limit as the picture before. Not half a frame exactly: at 60 on a
    // 120 Hz screen one missed vsync is 25 ms, on the line.
    const uint64_t gap = now_ns - s->drew_ns;
    const bool missed = s->fps && s->drew_ns && s->drew_fps == s->fps && now_ns > s->drew_ns && gap < AWAY_NS
        && gap > 1400000000ull / (s->fps ? s->fps : 60);
    s->drew_ns = now_ns;
    s->drew_fps = s->fps;
    if (s->gpu.timed_kind && s->gpu.timed_kind <= SCENE_KINDS)
        judge(s, s->gpu.timed_kind - 1, s->gpu.timed_ns, missed, now_ns);
    s->govern[kind].shown_permille = (uint32_t)(s->scale * 1000.0f + 0.5f);
    if (s->asked == kind + 1 && s->asked_ns) {
        if (!s->govern[kind].first_ms) {
            uint64_t end_ns = now_ns; // offscreen time is made up
#ifdef __ANDROID__
            // A phone's is its vsync, from before the work, and all of a first picture may be made in one tick: read
            // the vsyncs' clock now that it is handed over. A failed read is before `asked_ns`: missing, as is backwards.
            if (!s->offscreen) {
                struct timespec t;
                end_ns = clock_gettime(CLOCK_MONOTONIC, &t) ? 0 : (uint64_t)t.tv_sec * 1000000000ull + (uint64_t)t.tv_nsec;
            }
#endif
            if (end_ns >= s->asked_ns) s->govern[kind].first_ms = 1 + (uint32_t)((end_ns - s->asked_ns) / 1000000);
        }
        s->asked_ns = 0;
    }
    s->stats.frames++;
    s->govern[kind].drawn++;
    // A kind that has just become whole is written out now: the app may be gone before anything is built ahead.
    // The screen saver's stills too, into a file of their own: it is the only offscreen scene that is given one.
    if (s->gpu.built && (!s->offscreen || s->gpu.bedside) && gpu_cache_save(&s->gpu)) s->gpu.built = false;
    if (s->world.hand.from == SCENE_NONE) stage_keep(&s->gpu, kind); // once a hand-over is over
    // Nothing follows a still, so what it can do without goes at once.
    if (s->world.state.calm) {
        targets_trim(&s->gpu, false);
        pet_trim(&s->gpu);
    }
    s->stats.triangles = kind == SCENE_SIGNAL
        ? SIGNAL_POINTS + picture.signal.pulse_count * PULSE_SPRITES * 2u
        : kind == SCENE_GLASS ? picture.glass.vertices / 3u * picture.glass.instances + 1u : (uint32_t)WORLD_INDICES / 3u + 3u;
    if (kind >= SCENE_STRAND) {
        const StageFrame *f = &picture.stage[kind - SCENE_STRAND];
        s->stats.triangles = 0;
        for (uint32_t i = 0; i < f->draws; i++) s->stats.triangles += f->draw[i].count / 3u * f->draw[i].instances;
    }
    s->stats.triangles += s->gpu.pet.triangles;
    s->stats.width = size.width;
    s->stats.height = size.height;
    return DREW;
}

OpagentScene *scene_host_create(uint32_t seed, float start) {
    OpagentScene *s = calloc(1, sizeof(*s));
    if (s == NULL) return NULL;
    s->seed = seed;
    s->scale = s->wishes.scale = 1.0f;
    s->fps = s->wishes.fps = 60;
    if (!scene_world_open(&s->world, start)) {
        free(s);
        return NULL;
    }
    pthread_mutex_init(&s->lock, NULL); // cannot fail with default attributes
    pthread_mutex_init(&s->wishes.lock, NULL);
    return s;
}

// Lets go of the window. The GPU has finished with it when this returns.
static void leave_window(OpagentScene *s) {
    if (s->gpu.device) {
        targets_close(&s->gpu, false); // leaves the GPU idle
        stage_drop_unused(&s->gpu, s->world.hand.to, 0, 0); // hidden: only what brings this look back fast stays
    }
    if (s->window) hold_window(s->window, false);
    s->window = NULL;
    s->fits = false;
}

void scene_host_destroy(OpagentScene *s) {
    if (s == NULL) return;
    enter(s);
    leave_window(s);
    gpu_close(&s->gpu);
    pthread_mutex_unlock(&s->lock);
    pthread_mutex_destroy(&s->lock);
    pthread_mutex_destroy(&s->wishes.lock);
    free(s);
}

static void size_to(OpagentScene *s, uint32_t width, uint32_t height) {
    if (s->width == width && s->height == height) return;
    s->width = width;
    s->height = height;
    s->fits = false;
}

void scene_host_set_surface(OpagentScene *s, void *window, uint32_t width, uint32_t height) {
    if (s == NULL) return;
    enter(s);
    bool moved = window != s->window || s->offscreen;
    if (moved) {
        if (s->offscreen) gpu_close(&s->gpu); // made without the display's extensions
        leave_window(s);
        s->offscreen = false;
        if (window) hold_window(window, true);
        s->window = window;
    }
    size_to(s, width, height);
    s->news = true;
    s->lost = false;
    s->failures = 0;
    s->pet_failures = 0;
    s->busy = 0;
    s->retry_ns = 0;
    scene_world_rest(&s->world);
    if (moved) scene_world_arrive(&s->world);
    pthread_mutex_lock(&s->wishes.lock);
    s->wishes.has_touch = false; // it was for the window before
    pthread_mutex_unlock(&s->wishes.lock);
    pthread_mutex_unlock(&s->lock);
}

void scene_host_resize(OpagentScene *s, uint32_t width, uint32_t height) {
    if (s == NULL) return;
    enter(s);
    size_to(s, width, height);
    if (!s->fits) scene_world_rest(&s->world);
    pthread_mutex_unlock(&s->lock);
}

void scene_host_set_state(OpagentScene *s, const OpagentSceneState *state) {
    if (s == NULL || state == NULL) return;
    pthread_mutex_lock(&s->wishes.lock);
    s->wishes.state = *state;
    s->wishes.has_state = true;
    pthread_mutex_unlock(&s->wishes.lock);
}

void scene_host_touch(OpagentScene *s, float x, float y) {
    if (s == NULL) return;
    pthread_mutex_lock(&s->wishes.lock);
    if (x == x && y == y) {
        s->wishes.touch_x = x;
        s->wishes.touch_y = y;
        s->wishes.has_aim = true;
    }
    // One nobody would see now must not turn up later. NaN is no place at all.
    s->wishes.has_touch = !s->wishes.paused && !s->wishes.state.calm && x == x && y == y;
    pthread_mutex_unlock(&s->wishes.lock);
}

void scene_host_set_panels(OpagentScene *s, const OpagentPanel *panels, uint32_t count) {
    if (s == NULL) return;
    if (panels == NULL) count = 0;
    if (count > SCENE_PANELS) count = SCENE_PANELS;
    pthread_mutex_lock(&s->wishes.lock);
    if (count) memcpy(s->wishes.panels, panels, count * sizeof(*panels));
    s->wishes.panel_count = count;
    pthread_mutex_unlock(&s->wishes.lock);
}

void scene_host_set_stage(OpagentScene *s, const OpagentStage *stage) {
    if (s == NULL || stage == NULL) return;
    pthread_mutex_lock(&s->wishes.lock);
    s->wishes.stage = *stage;
    s->wishes.has_stage = true;
    pthread_mutex_unlock(&s->wishes.lock);
}

void scene_host_set_ambience(OpagentScene *s, const OpagentAmbience *ambience) {
    if (s == NULL || ambience == NULL) return;
    pthread_mutex_lock(&s->wishes.lock);
    s->wishes.ambience = *ambience;
    s->wishes.has_ambience = true;
    pthread_mutex_unlock(&s->wishes.lock);
}

void scene_host_set_pet(OpagentScene *s, const OpagentPet *pet) {
    if (s == NULL) return;
    pthread_mutex_lock(&s->wishes.lock);
    s->wishes.has_pet = pet != NULL;
    if (pet) s->wishes.pet = *pet;
    pthread_mutex_unlock(&s->wishes.lock);
}

void scene_host_stir(OpagentScene *s) {
    if (s == NULL) return;
    pthread_mutex_lock(&s->wishes.lock);
    s->wishes.has_stir = true;
    pthread_mutex_unlock(&s->wishes.lock);
}

void scene_host_set_quality(OpagentScene *s, float render_scale, uint32_t fps) {
    if (s == NULL) return;
    pthread_mutex_lock(&s->wishes.lock);
    s->wishes.scale = render_scale >= 0.25f ? (render_scale < 1.0f ? render_scale : 1.0f) : 0.25f; // NaN: 0.25
    s->wishes.fps = fps >= 90 ? 120 : fps >= 45 ? 60 : fps >= 25 ? 30 : fps >= 18 ? 20 : fps ? 15 : 0; // 0: come to rest
    pthread_mutex_unlock(&s->wishes.lock);
}

void scene_host_set_voyage_view(OpagentScene *s, uint32_t view) {
    if (s != NULL) atomic_store(&s->voyage_view, view == 1u);
}

void scene_host_set_cache(OpagentScene *s, const char *path) {
    if (s == NULL || path == NULL || strlen(path) >= sizeof(s->cache_path)) return;
    enter(s);
    strcpy(s->cache_path, path);
    pthread_mutex_unlock(&s->lock);
}

uint32_t scene_host_prepare(OpagentScene *s) {
    if (s == NULL) return 0;
    if (atomic_load(&s->callers) != 0) return 1;
    pthread_mutex_lock(&s->lock);
    uint32_t more = 0;
    // Only beside a scene that draws well: the passes are for the window's pixel format.
    if (s->gpu.device && s->fits && visible(s) && s->failures == 0 && !s->world.state.calm) {
        const uint32_t on = s->world.hand.to;
        // He was asked for, so he comes first.
        const int him = s->has_pet && s->pet_failures < PET_TRIES ? pet_prepare(&s->gpu, on) : 0;
        // Panels, then the two looks likely next: Strand and Cast, which "Day and night" goes between, and Workshop
        // where one of those is on.
        const uint32_t likely[] = { FLAT, on == SCENE_STRAND ? SCENE_CAST : SCENE_STRAND,
            on == SCENE_STRAND || on == SCENE_CAST ? SCENE_WORLD : SCENE_CAST };
        uint32_t i = 0;
        while (i < 3 && s->gpu.passes[likely[i]].whole) i++;
        if (him > 0) more = 1;
        else if (him < 0) {
            pet_failed(s);
            more = 1;
        } else if (i == 3 && stage_quiet_step(&s->gpu, on)) more = 1; // last: it only makes the look cheaper
        else if (i == 3) gpu_cache_save(&s->gpu);
        else if (gpu_pass_step(&s->gpu, likely[i])) more = 1;
        else { // half made is never kept
            gpu_close(&s->gpu);
            s->fits = false;
        }
    }
    pthread_mutex_unlock(&s->lock);
    return more;
}

void scene_host_pause(OpagentScene *s) {
    if (s == NULL) return;
    pthread_mutex_lock(&s->wishes.lock);
    s->wishes.paused = true;
    s->wishes.has_touch = false;
    pthread_mutex_unlock(&s->wishes.lock);
}

void scene_host_resume(OpagentScene *s) {
    if (s == NULL) return;
    pthread_mutex_lock(&s->wishes.lock);
    if (s->wishes.paused) s->wishes.rest = true;
    s->wishes.paused = false;
    pthread_mutex_unlock(&s->wishes.lock);
}

static void take_wishes(OpagentScene *s) {
    Wishes *w = &s->wishes;
    pthread_mutex_lock(&w->lock);
    if (w->has_aim) scene_world_aim(&s->world, w->touch_x, w->touch_y); // first: a new kind starts from there
    if (w->has_aim || (w->has_state && (w->state.pointer_x != s->world.state.pointer_x
            || w->state.pointer_y != s->world.state.pointer_y || w->state.page != s->world.state.page))) s->stirred = true;
    if (w->has_state) {
        const OpagentSceneState *a = &w->state, *b = &s->world.state;
        // All but the finger: a covered scene does not follow the hand.
        if (a->time_of_day != b->time_of_day || a->calm != b->calm || a->kind != b->kind || a->agents != b->agents || a->year != b->year
            || a->page != b->page || a->accent != b->accent || a->theme_strength != b->theme_strength
            || a->sky != b->sky || a->horizon != b->horizon || a->ground != b->ground) s->news = true;
        scene_world_state(&s->world, &w->state);
    }
    if (w->has_stage) { // after the state: a still is out of date when either changes
        if (memcmp(&s->stage, &w->stage, sizeof(s->stage)) != 0) s->news = true;
        s->stage = w->stage;
        scene_world_stage_set(&s->world, &w->stage);
        s->stirred = true;
        w->has_stage = false;
    }
    if (w->has_ambience) {
        scene_world_ambience_set(&s->world, &w->ambience);
        s->news = true;
        w->has_ambience = false;
    }
    const bool view = atomic_load(&s->voyage_view);
    if (view != s->view_told) { // another view is another picture, under a panel and at rest too
        s->view_told = view;
        s->news = s->stirred = true;
        if (s->world.state.calm) s->world.stale = 1;
    }
    if (w->has_stir) s->stirred = true;
    w->has_stir = false;
    bool rest = w->rest;
    if (rest) { // shown again: a display that was stalled gets a fresh start, a failing GPU does not
        s->busy = 0;
        if (s->failures == 0) s->retry_ns = 0;
    }
    if (w->scale != s->scale && !governed(s)) { // a governed scene picks its own
        s->scale = w->scale;
        s->fits = false;
        rest = true;
    }
    s->fps = w->fps;
    s->paused = w->paused;
    // While the display takes nothing, touches would pile up and all show at once after it. One waits out a short hold-up,
    // and none a long one.
    bool stalled = s->busy > 3 || s->failures != 0;
    if (w->has_touch && visible(s) && s->busy == 0 && !stalled)
        scene_world_touch(&s->world, (float)s->width / (float)s->height, w->touch_x, w->touch_y);
    if (s->busy == 0 || stalled) w->has_touch = false;
    bool other = s->panel_count != w->panel_count || memcmp(s->panels, w->panels, w->panel_count * sizeof(*w->panels)) != 0;
    if (other) {
        s->news = true;
        s->stirred = true;
        memcpy(s->panels, w->panels, sizeof(s->panels));
        s->panel_count = w->panel_count;
        if (s->world.state.calm) s->world.stale = 1; // a still picture with other panels is another one
    }
    bool gone = false;
    if (w->has_pet != s->has_pet || (w->has_pet && memcmp(&s->pet, &w->pet, sizeof(s->pet)) != 0)) {
        if (!w->has_pet) { // nothing of his stays
            gone = true;
            s->rig_open = false;
            s->pet_alpha = 0.0f;
            s->pet_ns = 0;
        }
        if (w->has_pet != s->has_pet || (w->has_pet && w->pet.kind != s->pet.kind)) s->pet_failures = 0; // chosen anew
        s->news = true;
        s->has_pet = w->has_pet;
        s->pet = w->pet;
        if (s->world.state.calm) s->world.stale = 1; // a still picture with another pet in it is another one
    }
    bool back = w->rest;
    if (rest) s->news = true; // shown again, or another scale: the picture has to be made anew
    w->has_state = w->has_aim = w->rest = false;
    pthread_mutex_unlock(&w->lock);
    if (gone && s->gpu.device) pet_close(&s->gpu); // it waits for the GPU, so never under the wishes' lock
    if (rest) scene_world_rest(&s->world);
    if (back) scene_world_arrive(&s->world); // nobody saw the middle of it
}

uint32_t scene_host_tick(OpagentScene *s, uint64_t now_ns) {
    if (s == NULL) return SCENE_REST;
    if (atomic_load(&s->callers) != 0) return SCENE_WAIT;
    pthread_mutex_lock(&s->lock);
    take_wishes(s);
    uint32_t answer = SCENE_REST;
    if (s->lost) answer = SCENE_LOST;
    else if (visible(s)) {
        if (s->gpu.device && stage_maps_land(&s->gpu)) {
            s->world.stale = 1; // a still picture too
            s->news = true;
        }
        // A clock that went back must not hold a retry up for ever.
        bool wait = now_ns < s->retry_ns && s->retry_ns - now_ns <= RETRY_NS * TRIES;
        const SceneHandover held = s->world.hand;
        uint32_t step = wait ? WORLD_WAIT : scene_world_step(&s->world, now_ns, s->fps);
        if (step == WORLD_WAIT) answer = SCENE_WAIT;
        else if (step == WORLD_DRAW) {
            Outcome o = draw(s, now_ns);
            if (o == DREW) {
                s->failures = 0;
                s->busy = 0;
                s->world.stale = s->owed; // PET_TRIES ends it
                s->owed = false;
                answer = SCENE_DREW;
            } else if (o != COVERED) {
                // A tick that only built a piece showed nothing, so the crossing has not moved: it would start with a jump.
                if (o == BUILDING) s->world.hand = held;
                if (o != BUILDING) s->news = true; // no picture came of it
                answer = o == BUILDING ? SCENE_WAIT : recover(s, o, now_ns);
            }
        } else if (step != WORLD_REST) answer = give_up(s); // Blood trapped
        // A still waits for its maps.
        if (answer == SCENE_REST && s->gpu.device && s->world.hand.to == SCENE_VOYAGE && stage_maps_pending(&s->gpu))
            answer = SCENE_WAIT;
    } else if (s->paused && s->gpu.device) { // only when hidden: it waits for the GPU
        // The shell stops ticking when it hides, and ticks once more when it has been away for long.
        targets_trim(&s->gpu, true);
        s->gpu.DeviceWaitIdle(s->gpu.device);
        for (uint32_t at = SCENE_STRAND; at < SCENE_KINDS; at++) stage_drop(&s->gpu, at);
    }
    pthread_mutex_unlock(&s->lock);
    return answer;
}

// One number about one kind, for the smoothness report: 0 GPU µs at rest, 1 the same while moving, 2 render scale in
// thousandths, 3 ms to the first picture, 4 how often the scale stepped, 5 pictures made, 6 GPU ms spent on them. 7 is
// the frames a second the look on show needs, whatever `kind`. Why a scale below the most stays: 8 the share in
// thousandths of the last whole window that had room for a step up, 9 frames in the window now, 10 seconds before a step
// up is allowed. 0 for what has not been seen.
uint64_t scene_host_figure(OpagentScene *s, uint32_t kind, uint32_t which) {
    if (s == NULL || kind >= SCENE_KINDS) return 0;
    enter(s);
    const Govern *g = &s->govern[kind];
    const uint64_t all[] = { g->rest_ns / 1000, g->move_ns / 1000, g->shown_permille, g->first_ms, g->steps, g->drawn,
        g->spent_ns / 1000000 };
    uint64_t answer = which < sizeof(all) / sizeof(all[0]) ? all[which] : 0;
    if (which == 7) {
        answer = scene_world_pace(&s->world);
        // The pet breathes and blinks on any look: too slow and it shows. Asleep he hardly moves.
        if (s->has_pet && s->pet.shown && s->pet.state != 1u && answer < 20) answer = 20;
    } else if (which == 8) answer = g->room_permille;
    else if (which == 9) answer = g->judged;
    else if (which == 10) answer = g->blocked_ns > g->seen_ns ? (g->blocked_ns - g->seen_ns) / 1000000000ull : 0;
    pthread_mutex_unlock(&s->lock);
    return answer;
}

void scene_host_stats(OpagentScene *s, OpagentSceneStats *out) {
    if (s == NULL || out == NULL) return;
    enter(s);
    s->stats.gpu_bytes = s->gpu.bytes;
    memcpy(s->stats.device, s->gpu.name, sizeof(s->stats.device));
    *out = s->stats;
    for (uint32_t i = 0; i < sizeof(s->gpu.lazy) / sizeof(s->gpu.lazy[0]); i++) {
        if (!s->gpu.lazy[i].memory) continue;
        VkDeviceSize committed = 0;
        s->gpu.GetDeviceMemoryCommitment(s->gpu.device, s->gpu.lazy[i].memory, &committed); // waits for nothing
        out->lazy_bytes += s->gpu.lazy[i].size;
        out->lazy_committed += committed;
    }
    pthread_mutex_unlock(&s->lock);
}

void scene_host_set_offscreen(OpagentScene *s, uint32_t width, uint32_t height) {
    if (s == NULL) return;
    enter(s);
    if (!s->offscreen) {
        leave_window(s);
        gpu_close(&s->gpu);
        s->offscreen = true;
    }
    size_to(s, width, height);
    s->news = true;
    s->lost = false;
    s->failures = 0;
    s->busy = 0;
    s->retry_ns = 0;
    scene_world_rest(&s->world);
    pthread_mutex_unlock(&s->lock);
}

uint32_t scene_host_read(OpagentScene *s, uint8_t *rgba, size_t len) {
    if (s == NULL || rgba == NULL) return 0;
    enter(s);
    const Targets *t = &s->gpu.targets;
    bool ok = t->readable && len == (size_t)t->extent.width * t->extent.height * 4;
    // The screen saver's still: turn its faint glows to true black on the way out. The pet's alpha is part of the picture.
    if (ok && s->stage.night == STAGE_BEDSIDE) {
        const uint8_t *src = t->copy.mapped;
        for (size_t i = 0; i < len; i += 4) {
            const uint8_t r = src[i], g = src[i + 1], b = src[i + 2];
            const bool black = r <= 6 && g <= 6 && b <= 6;
            rgba[i] = black ? 0 : r;
            rgba[i + 1] = black ? 0 : g;
            rgba[i + 2] = black ? 0 : b;
            rgba[i + 3] = src[i + 3];
        }
    } else if (ok) memcpy(rgba, t->copy.mapped, len);
    pthread_mutex_unlock(&s->lock);
    return ok;
}
