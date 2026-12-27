// The Blood side, as the host sees it: ../world.blood and the file of each scene. Every call answers 0 if Blood trapped.
#ifndef SCENE_WORLD_H
#define SCENE_WORLD_H

#include "scene.h"

enum { WORLD_REST = 1, WORLD_WAIT = 2, WORLD_DRAW = 3 };
enum { WORLD_COLS = 97, WORLD_ROWS = 161 };
#define WORLD_VERTICES ((size_t)WORLD_COLS * WORLD_ROWS)
#define WORLD_ROW_INDICES (60u * 6u + 6u * 6u) // ground, then trees: `fill_indices` in ../terrain.blood
#define WORLD_INDICES ((size_t)WORLD_ROW_INDICES * (WORLD_ROWS - 1u))

typedef struct SceneVertex { float position[3], patch, normal[3], open; } SceneVertex;

enum { SIGNAL_POINTS = 36000, SIGNAL_PULSES = 8 };
typedef struct SignalPoint { float x, z, seed; } SignalPoint;

// Mirrors `Handover` in ../handover.blood.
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
    uint8_t own[16384 - 112]; // Blood's own; it checks that it fits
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

// The three stages. Mirrors `Plan`, `Draws` and `StageFrame` in ../stage.blood.
enum { STAGE_KINDS = SCENE_KINDS - SCENE_STRAND, STAGE_PIPES = 4, STAGE_HALF = 4, STAGE_DRAWS = 12, STAGE_BLOCK = 1280 };
enum { BLEND_NONE, BLEND_OVER, BLEND_ADD, BLEND_MULTIPLY };
enum { DEPTH_NONE, DEPTH_TEST, DEPTH_WRITE };
typedef struct StagePipe { uint32_t blend, mesh, depth, cull, strip; } StagePipe;
typedef struct StagePlan {
    uint32_t samples;       // 1 or 4
    uint32_t vertex_floats; // 4, 8, 12 or 16 a vertex; vec4 attributes from location 0
    uint32_t vertex_count, index_count;
    uint32_t tex_w, tex_h;  // the baked texture, RGBA8; 0 for none
    uint32_t half_pipe, spare; // 1 + the pipe that draws the earlier pass at half size, or 0
    StagePipe pipe[STAGE_PIPES];
} StagePlan;
typedef struct StageDraw { uint32_t pipe, first, count, instances; } StageDraw;
typedef struct StageFrame {
    _Alignas(16) float block[STAGE_BLOCK / 4]; // the block of the shaders: the shared part, then the kind's own 256 bytes
    float clear[4];
    uint32_t draws, after;        // the last `after` draws go over the pet
    uint32_t hides;               // how much of the pet this scene hides, in thousandths
    uint32_t paper;               // how light the picture is, in thousandths
    StageDraw draw[STAGE_DRAWS];
    StageDraw half;               // the earlier pass at half size; a count of 0 is none
    float ground[4];              // with `paper`: the colour the picture stands on, as the picture holds it
} StageFrame;
// Who is on stage, from `OpagentPet`.
typedef struct StagePet { float feet, tall; uint32_t shown, kind, state, weather; float busy, x, room, at_x, at_feet, at_tall; } StagePet;

// Voyage: the wall clock it lays its journey out from, and where its ship seats the pet (feet across, down, height).
uint32_t scene_world_voyage_view(SceneWorld *world, uint32_t seat);
uint32_t scene_world_voyage_moment(SceneWorld *world, uint32_t day, float second);
uint32_t scene_world_voyage_seat(const SceneWorld *world, uint32_t width, uint32_t height, float out[4]);
uint32_t scene_world_clockwork_seat(const SceneWorld *world, uint32_t width, uint32_t height, float out[4]);
uint32_t scene_world_ambience_set(SceneWorld *world, const OpagentAmbience *ambience);
uint32_t scene_world_stage_set(SceneWorld *world, const OpagentStage *stage);
uint32_t scene_world_stage_night(const SceneWorld *world);
uint32_t scene_world_stage_plan(uint32_t kind, StagePlan *out);
uint32_t scene_world_stage_mesh(uint32_t kind, uint32_t seed, float *vertices, size_t floats, uint32_t *indices, size_t count);
uint32_t scene_world_stage_bake(uint32_t kind, uint32_t seed, uint8_t *rgba, size_t len);
uint32_t scene_world_stage_frame(SceneWorld *world, uint32_t kind, uint32_t width, uint32_t height,
    const StagePet *pet, StageFrame *out);

_Static_assert(sizeof(OpagentStage) == 352 && sizeof(StagePlan) == 112 && sizeof(StageFrame) == 1536 && sizeof(StagePet) == 48,
    "layout shared with Blood");
_Static_assert(sizeof(SceneVertex) == 32 && sizeof(OpagentSceneState) == 52, "layout shared with Blood");
_Static_assert(sizeof(SceneHandover) == 36 && sizeof(SceneWorld) == 16384 && sizeof(SceneFrame) == 304 && sizeof(SignalFrame) == 768, "layout shared with Blood");

uint32_t scene_world_open(SceneWorld *world, float start);
uint32_t scene_world_state(SceneWorld *world, const OpagentSceneState *wish);
uint32_t scene_world_step(SceneWorld *world, uint64_t now_ns, uint32_t fps);
uint32_t scene_world_pace(const SceneWorld *world);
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
enum { PET_BLOCK = (1 + 3 + 1 + 1 + 9 + 4 + 64 * 4 + 3) * 16, PET_RIG = 1024 };
typedef struct PetFrame { _Alignas(16) uint8_t block[PET_BLOCK]; uint32_t beans, tubes, eggs, mirror; } PetFrame;

uint32_t scene_world_pet_open(void *rig, const PetInput *input);
uint32_t scene_world_pet_step(void *rig, const PetInput *input, float dt);
uint32_t scene_world_pet_frame(const void *rig, const PetPlace *place, uint32_t kind, float day, const PetTheme *theme,
    PetFrame *out);
// The screen saver's light on him (../bedside.blood).
uint32_t scene_world_seat_pet(PetFrame *out);
uint32_t scene_world_bedside_pet(uint32_t kind, PetFrame *out);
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
void scene_host_set_stage(OpagentScene *scene, const OpagentStage *stage);
void scene_host_set_quality(OpagentScene *scene, float render_scale, uint32_t fps);
uint32_t scene_host_tick(OpagentScene *scene, uint64_t frame_time_ns);
void scene_host_pause(OpagentScene *scene);
void scene_host_resume(OpagentScene *scene);
void scene_host_stats(OpagentScene *scene, OpagentSceneStats *out);
void scene_host_set_offscreen(OpagentScene *scene, uint32_t width, uint32_t height);
uint32_t scene_host_read(OpagentScene *scene, uint8_t *rgba, size_t len);

#endif
