// The Blood side, as the host sees it: ../world.blood and the file of each scene. Every call answers 0 if Blood trapped.
#ifndef SCENE_WORLD_H
#define SCENE_WORLD_H

#include "scene.h"

enum { WORLD_REST = 1, WORLD_WAIT = 2, WORLD_DRAW = 3 };
enum { WORLD_COLS = 97, WORLD_ROWS = 161 };
#define WORLD_VERTICES ((size_t)WORLD_COLS * WORLD_ROWS)
#define WORLD_ROW_INDICES ((WORLD_COLS - 1u) * 6u)
#define WORLD_INDICES ((size_t)WORLD_ROW_INDICES * (WORLD_ROWS - 1u))

typedef struct SceneVertex { float position[3], patch, normal[3], open; } SceneVertex;

enum { SIGNAL_POINTS = 36000, SIGNAL_PULSES = 8 };
typedef struct SignalPoint { float x, z, seed; } SignalPoint;

// Mirrors `Handover` in ../handover.blood.
enum { SCENE_KINDS = 3 };
#define SCENE_NONE 0xffffffffu
#define SCENE_STILL 0xfffffffeu
typedef struct SceneHandover {
    uint32_t from, to; // the scene that leaves (or SCENE_STILL, the kept picture, or SCENE_NONE) and the one that arrives
    uint32_t keep;     // keep this frame's picture: it is the next move's SCENE_STILL
    uint32_t next;
    float progress, x, y, speed, way;
} SceneHandover;

typedef struct SceneWorld {
    uint64_t last_ns, due_ns;
    OpagentSceneState state;
    uint32_t started, stale;
    SceneHandover hand;
    uint8_t own[4096 - 112]; // Blood's own; it checks that it fits
} SceneWorld;

typedef struct SceneFrame {
    float block[56]; // the `Frame` block of the shaders
    uint32_t first_row, spare[3];
    float gusts[16];
} SceneFrame;

typedef struct SignalFrame {
    float clip[16], eye[3], pixels, night[3], rest[17];
    float moving[20 + 32 + 96];
    uint32_t pulse_count, spare[3]; // all of it is the block of the shaders
} SignalFrame;

typedef struct GlassFrame {
    uint32_t vertices, instances;
    uint8_t own[1024 - 8]; // the rest is between Blood and the shaders
} GlassFrame;

_Static_assert(sizeof(SceneVertex) == 32 && sizeof(OpagentSceneState) == 48, "layout shared with Blood");
_Static_assert(sizeof(SceneHandover) == 36 && sizeof(SceneWorld) == 4096 && sizeof(SceneFrame) == 304 && sizeof(SignalFrame) == 768, "layout shared with Blood");

uint32_t scene_world_open(SceneWorld *world, float start);
uint32_t scene_world_state(SceneWorld *world, const OpagentSceneState *wish);
uint32_t scene_world_step(SceneWorld *world, uint64_t now_ns, uint32_t fps);
uint32_t scene_world_rest(SceneWorld *world);
uint32_t scene_world_arrive(SceneWorld *world);
uint32_t scene_world_aim(SceneWorld *world, float x, float y);
uint32_t scene_world_frame(const SceneWorld *world, float aspect, SceneFrame *out);
uint32_t scene_world_signal(const SceneWorld *world, float aspect, float height, SignalFrame *out);
uint32_t scene_world_glass(const SceneWorld *world, float aspect, float height, GlassFrame *out);
uint32_t scene_world_touch(SceneWorld *world, float aspect, float x, float y);
uint32_t scene_world_points(SignalPoint *points, size_t count);
uint32_t scene_world_mesh(uint32_t seed, SceneVertex *vertices, size_t vertex_count, uint16_t *indices, size_t index_count);

// Bloody: `PetInput`, `PetPlace`, `PetFrame` and `Theme` in Blood.
typedef struct PetInput { uint32_t state, weather, hat, calm, touches; float busy, look_x, look_y; uint32_t kind, feel; } PetInput;
typedef struct PetPlace { float x, y, tall, aspect, head; } PetPlace;
typedef struct PetTheme { uint32_t sky, horizon, ground, accent; float strength; } PetTheme;
// The shaders' block, then how many to draw.
enum { PET_BLOCK = (1 + 3 + 1 + 1 + 9 + 4 + 64 * 4) * 16, PET_RIG = 1024 };
typedef struct PetFrame { _Alignas(16) uint8_t block[PET_BLOCK]; uint32_t beans, tubes, eggs, mirror; } PetFrame;

uint32_t scene_world_pet_open(void *rig, const PetInput *input);
uint32_t scene_world_pet_step(void *rig, const PetInput *input, float dt);
uint32_t scene_world_pet_frame(const void *rig, const PetPlace *place, uint32_t kind, float day, const PetTheme *theme,
    PetFrame *out);
float scene_world_pet_ride(const SceneWorld *world, float aspect, float x, float y);
uint32_t scene_world_pet_grid(uint32_t cols, uint32_t rows, uint16_t *indices, size_t count);

// What ../library.blood passes the calls of scene.h on to.
OpagentScene *scene_host_create(uint32_t seed, float start);
void scene_host_destroy(OpagentScene *scene);
void scene_host_set_surface(OpagentScene *scene, void *window, uint32_t width, uint32_t height);
void scene_host_resize(OpagentScene *scene, uint32_t width, uint32_t height);
void scene_host_set_state(OpagentScene *scene, const OpagentSceneState *state);
void scene_host_touch(OpagentScene *scene, float x, float y);
void scene_host_stir(OpagentScene *scene);
void scene_host_set_pet(OpagentScene *scene, const OpagentPet *pet);
void scene_host_set_panels(OpagentScene *scene, const OpagentPanel *panels, uint32_t count);
void scene_host_set_quality(OpagentScene *scene, float render_scale, uint32_t fps);
uint32_t scene_host_tick(OpagentScene *scene, uint64_t frame_time_ns);
void scene_host_pause(OpagentScene *scene);
void scene_host_resume(OpagentScene *scene);
void scene_host_stats(OpagentScene *scene, OpagentSceneStats *out);
void scene_host_set_offscreen(OpagentScene *scene, uint32_t width, uint32_t height);
uint32_t scene_host_read(OpagentScene *scene, uint8_t *rgba, size_t len);

#endif
