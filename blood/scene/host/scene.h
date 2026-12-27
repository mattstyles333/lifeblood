// Opagent's living wallpaper: a 3D scene on its own surface, under the interface.
//
// Any thread may call any function but opagent_scene_destroy, which must be the last call: stop ticking first.
// set_state, touch, set_panels, set_stage, set_quality, pause and resume never wait for the GPU; the next tick takes them up. When
// opagent_scene_set_surface(scene, NULL, 0, 0) returns, the old window is no longer in use, so
// surfaceDestroyed can return too.
//
// Call opagent_scene_tick once a vsync while it answers SCENE_WAIT or SCENE_DREW. On SCENE_REST, stop asking for
// vsyncs until the next set_surface, resize, set_state, set_panels, set_stage, set_quality or resume.
#ifndef OPAGENT_SCENE_H
#define OPAGENT_SCENE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct OpagentScene OpagentScene;

enum {
    SCENE_REST = 1, // Nothing to draw: hidden, paused, or calm with its one frame shown.
    SCENE_WAIT = 2, // Nothing this vsync (the frame limit, or a busy display). Ask again next vsync.
    SCENE_DREW = 3,
    SCENE_LOST = 4  // The GPU failed too often. Show something else; the next new surface tries again.
};

// Each theme's number, as its row in ../../kit/themes.blood and the constants in ../world.blood say it.
enum { SCENE_LAND = 0, SCENE_SIGNAL = 1, SCENE_GLASS = 2, SCENE_STRAND = 3, SCENE_CAST = 4, SCENE_WORLD = 5, SCENE_VOYAGE = 6,
    SCENE_CLOCKWORK = 7, SCENE_INSIDE = 8, SCENE_WINDOW = 9, SCENE_DEEP = 10, SCENE_SHORE = 11, SCENE_DESERT = 12,
    SCENE_JUNGLE = 13, SCENE_VOLCANO = 14, SCENE_ICE = 15, SCENE_NIXIE = 16, SCENE_WEB = 17,
    SCENE_FILINGS = 18, SCENE_CANDLES = 19, SCENE_CITY = 20, SCENE_HIVE = 21, SCENE_KINDS };

// Mirrors `State` in ../world.blood. Colours are 0xRRGGBB.
typedef struct OpagentSceneState {
    float time_of_day;          // 0 is midnight, 0.5 noon
    float pointer_x, pointer_y; // finger or tilt, -1..1
    float page;                 // home page position, fractions while swiping
    uint32_t calm;              // not 0: one still frame, then rest
    uint32_t sky, horizon, ground, accent;
    float theme_strength;       // 0 natural colours, 1 all theme
    uint32_t kind;              // one of SCENE_LAND to SCENE_HIVE. A change hands over in 900 ms from the last
                                // touch; it may change again midway. Calm goes straight to the new still
    uint32_t agents;            // pulses that travel the field of Signal, 0 to 8
    uint32_t year;              // the season and the day, as ../year.blood reads it; 0 is a plain day
} OpagentSceneState;

// A panel of the interface, in fractions of the window from its top left; `corner` is a radius in fractions of the width.
typedef struct OpagentPanel {
    float x, y, w, h, corner;
    float strength; // how far the scene under it is softened and dimmed, 0..1
} OpagentPanel;

enum { SCENE_PANELS = 8 };

// Something the interface has laid out that the scene draws under or beside: window fractions from the top left.
typedef struct OpagentMark {
    float x, y, w, h;
    uint32_t kind;
    float weight; // 0..1 fades it
} OpagentMark;

enum { MARK_ASK = 1, MARK_WORKING = 2, MARK_COMING = 3, MARK_DONE = 4, MARK_BUTTON = 5, MARK_FLOOR = 6 };
enum { STAGE_MARKS = 12 };
enum { STAGE_BEDSIDE = 2 }; // `OpagentStage.night` of the screen saver: see ../bedside.blood

// What the stages (Strand, Cast, World) are told about the interface. Mirrors `Stage` in ../stage.blood.
typedef struct OpagentStage {
    float clock_x, clock_y, clock_w, clock_h; // where the time stands, window fractions; w 0 = no clock
    uint32_t digits;                          // 0xHHMM as four 4-bit digits; 0xF in a place = empty (12-hour clock)
    float home, sessions, sheet, other;       // how much each view is on screen, 0..1; the scene moves with them
    float text;                               // Android's text size factor
    uint32_t needs;                           // something waits for the owner
    uint32_t mark_count;
    OpagentMark marks[STAGE_MARKS];
    uint32_t weather;                         // as `OpagentPet.weather`, for when no pet is shown
    uint32_t night;                           // not 0 while the interface wears its night colours
    float charge;                             // the battery, 0..1; 0 while nobody has said
    uint32_t charging;                        // not 0 on a charger
} OpagentStage;

// The weather and the music, for every look, with a pet or without (../ambience.blood mirrors it). Amounts 0..1, eased by
// the scene; all nothing changes no picture.
typedef struct OpagentAmbience {
    float rain, snow, cloud, fog, sun, wind;
    uint32_t playing;  // not 0 while music plays
    uint32_t colour;   // the artwork's, 0xRRGGBB; 0 for none
    uint32_t indoors;  // not 0: the owner wants no weather in the scene
} OpagentAmbience;

typedef struct OpagentSceneStats {
    uint64_t frames;       // shown since create
    uint64_t gpu_bytes;    // allocated now, without the display's own buffers
    uint32_t triangles;    // in the last frame; for Signal, points and glows
    uint32_t width, height;// of the last picture, after render scale
    uint32_t recoveries;   // times the device or the surface was lost
    char device[64];
    uint64_t lazy_bytes;     // asked for as lazily allocated memory, not in `gpu_bytes`
    uint64_t lazy_committed; // how much of that the GPU really backs
} OpagentSceneStats;

// Bloody. The first eight, and `feel` at the end, mirror `PetInput` in ../pet.blood; the rest say where he stands.
typedef struct OpagentPet {
    uint32_t state, weather, hat, calm, touches;
    float busy, look_x, look_y;
    float feet, tall;           // his feet's y and his body's height, as parts of the window's height
    uint32_t shown;             // 0 while the interface has no room for him
    uint32_t cheap;             // not 0 while the phone is warm: a coarser mesh and fewer pixels
    uint32_t kind;              // which pet (`PetInput.kind`); one this build has no shape for draws nothing
    uint32_t roams;             // not 0: he may move or be back before the pager rests: keep his pictures, and make
                                // his ground for the whole window, so no step of a drag allocates, frees or waits
    float head;                 // how far above his feet what he holds may reach, as a part of the window's height;
                                // 0 is no limit
    uint32_t feel;              // how his day has been (`PetInput.feel`): 0 nothing, 1 to 4; any other is 0
    float x;                    // where his feet stand across, as a part of the window's width; 0 (or no number) is the
                                // middle. Kept far enough in for him to stay in the window. A change is sprung to.
    float suit;                 // the suit's height in the pet's own `tall`s (mech.c): he is in it, over the same
                                // feet; 0 is the plain pet
    // Picked up (../../app/toy.blood), in his units (half his width, y up): whether, the offset from his feet, the
    // stretch, the held point, the squash, the limbs' lag and where he looks. All 0 while he only stands.
    float toy[12];
} OpagentPet;

// `start` is where in the landscape the flight begins, 0..1. Touches no GPU until there is a surface. NULL if out of memory.
OpagentScene *opagent_scene_create(uint32_t seed, float start);
void opagent_scene_destroy(OpagentScene *scene);

// `window` is an ANativeWindow, or NULL when the surface goes away. The scene takes its own reference.
void opagent_scene_set_surface(OpagentScene *scene, void *window, uint32_t width, uint32_t height);
void opagent_scene_resize(OpagentScene *scene, uint32_t width, uint32_t height);
void opagent_scene_set_state(OpagentScene *scene, const OpagentSceneState *state);
// The scene answers a finger at x, y: 0..1 of the window from the top left. A ring in Signal, a gust in the land. Nothing
// happens when calm or while hidden. A change of kind starts from the last touch.
void opagent_scene_touch(OpagentScene *scene, float x, float y);
// A finger is moving somewhere the scene is told nothing else of: no shader is compiled under it.
void opagent_scene_stir(OpagentScene *scene);
// The panels over the scene now, all of them, the lowest first; more than SCENE_PANELS are left out. They stay until the
// next call. NULL or 0 for none, which costs nothing.
void opagent_scene_set_panels(OpagentScene *scene, const OpagentPanel *panels, uint32_t count);
// What the interface has on screen, for the stages. Like set_panels: any thread, never waits; the next tick takes it up,
// and the scene springs towards it. NULL is ignored.
void opagent_scene_set_stage(OpagentScene *scene, const OpagentStage *stage);
// As set_stage: any thread, never waits; the next tick takes it up. NULL is ignored.
void opagent_scene_set_ambience(OpagentScene *scene, const OpagentAmbience *ambience);
// `render_scale` 0.25..1 of the window's size; the display scales it up. `fps` is rounded to 15, 20, 30, 60 or 120; 0 runs
// time down to a still, after which `tick` answers REST.
void opagent_scene_set_quality(OpagentScene *scene, float render_scale, uint32_t fps);
// Where Voyage is seen from: 0 the ship from outside, 1 the pilot's seat. Its art is on the GPU only with 1. Any thread.
void opagent_scene_set_voyage_view(OpagentScene *scene, uint32_t view);
// Where the GPU's built pipelines are kept between starts: a file in the app's cache folder. Before the first surface.
// Without it, or with a file that doesn't fit this GPU and driver, they are built from nothing.
void opagent_scene_set_cache(OpagentScene *scene, const char *path);
// The pet over the scene, or NULL for none. With none there is nothing of his on the GPU. What he needs is built by
// `opagent_scene_prepare`, and he fades in once it is there. A calm still waits for it, one piece a tick; a desk picture
// builds it at once. If it can't be built, or drawing him keeps losing the device, the scene goes on without him until
// the next surface or choice.
void opagent_scene_set_pet(OpagentScene *scene, const OpagentPet *pet);
// Builds one piece of what will likely be needed next, for panels or for another theme: a mesh or one pipeline. At the
// end it has the cache saved, on a thread of its own. Call it from the ticking thread while nothing moves: it can take as
// long as a shader compile. Not 0: there
// is more, ask again later.
uint32_t opagent_scene_prepare(OpagentScene *scene);

uint32_t opagent_scene_tick(OpagentScene *scene, uint64_t frame_time_ns);
void opagent_scene_pause(OpagentScene *scene);
// Says (1), and takes back (0), that a thread is about to wait for the scene to let go of a window: a tick under way stops
// building after the piece it is on. From any thread, before asking the thread that ticks.
void opagent_scene_hurry(uint32_t on);
void opagent_scene_resume(OpagentScene *scene);
void opagent_scene_stats(OpagentScene *scene, OpagentSceneStats *out);

// Draws to memory instead of a window, for looking at the scene on a desk. A later set_surface goes back to a window.
void opagent_scene_set_offscreen(OpagentScene *scene, uint32_t width, uint32_t height);
// Copies the last offscreen picture out as RGBA rows from the top. 0 if there is none or `len` is not width * height * 4.
uint32_t opagent_scene_read(OpagentScene *scene, uint8_t *rgba, size_t len);

#ifdef __cplusplus
}
#endif
#endif
