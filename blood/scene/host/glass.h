// What the host has to know of Glass, besides the start of its frame in world.h.
#ifndef SCENE_GLASS_H
#define SCENE_GLASS_H

#include <stdbool.h>

// Four samples for each pixel, as the land has. false suits a form whose shader softens its own edges.
static const bool GLASS_SMOOTH_EDGES = false;

#endif
