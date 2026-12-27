// The pets' suit (mech.c), drawn by pet.c into the pet's own picture.
#ifndef OPAGENT_MECH_H
#define OPAGENT_MECH_H

#include "gpu.h"

#define PET_ROOM 5120u // PET_BLOCK up to a multiple of every GPU's alignment

enum { MECH_STAND, MECH_WALK, MECH_SIT, MECH_HOLD }; // HOLD: a hand on the figure beside him

typedef struct MechWish {
    float seconds, in; // `in`: 0 the porthole open and above the ground, 1 shut and standing
    uint32_t pose;
    bool calm, asleep, hands;
} MechWish;

typedef struct MechPose {
    float bones[120]; // ten bones of three rows of four
    float lift, lean; // of the body, for the pet inside it
    float lamp, open; // the core lamp's light; how far the porthole is open
} MechPose;

void mech_pose(const MechWish *wish, MechPose *out);

bool mech_open(Gpu *gpu); // the mesh, buffers and pipelines, once; after `pet_piece` has built the pet's own
void mech_begin(Gpu *gpu, uint32_t kind, const MechBlock *block, const uint8_t *inner);
void mech_draw(Gpu *gpu, VkCommandBuffer commands, uint32_t kind, uint32_t range);
void mech_close(Gpu *gpu);

// pet.c
bool pet_pipeline(Gpu *gpu, const uint32_t *vertex, size_t vertex_size, const uint32_t *fragment, size_t fragment_size,
    const VkPipelineVertexInputStateCreateInfo *input, bool solid, VkPipeline *out);

#endif
