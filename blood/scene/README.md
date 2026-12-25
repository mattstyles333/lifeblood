# scene

Opagent's living wallpaper: a 3D scene with its own surface, meant to sit under the interface. It builds one library,
`libopagent_scene.so`. The interface to it is `host/scene.h`.

- Blood (`world.blood`, `terrain.blood`, `light.blood`) owns the world: mesh, camera, light, motion, and whether a frame
  is due. It is functions over a `World` that the host keeps, with no globals and no allocation.
- `library.blood` exports the C interface and passes each call to the host.
- `host/` is C and Vulkan. `scene.c` holds the lock, the window and recovery; `device.c` and `targets.c` draw.
- `shaders/` is GLSL. `host/shaders_spv.h` is made from it and committed, so a build needs no shader compiler.

To change the look, edit `terrain.blood`, `light.blood`, the camera in `world.blood` (`view`) and `shaders/`. The host
needs to know only the vertex and `Frame` layouts, which `host/world.h` mirrors.

## Build

```sh
tools/build.sh android   # build/libopagent_scene.so, arm64
tools/build.sh desk      # the same code for this machine, and build/render
tools/shaders.sh         # after editing shaders/
build/render out.png 0.75 0.55   # time of day, where along the valley
```

Needs Blood 0.0.23 at `~/.local/opt/blood-0.0.23` (or `OPAGENT_BLOOD`) and an Android NDK. The desk build also needs
clang 16 or newer (`BLOOD_CC` if it isn't on the path) and a Vulkan driver; Mesa's software one will do.

## When it draws

- Never while paused, without a surface, or after `SCENE_REST`. The caller stops asking for vsyncs then.
- Calm shows one frame, and another only when the size, theme or five-minute time slot changes.
- Otherwise at most 30, 60 or 120 times a second. Render scale shrinks the buffers and the display scales them up.
- A lost surface or GPU is rebuilt after a growing pause. After five failures in a row it answers `SCENE_LOST` until the
  next `set_surface`.
