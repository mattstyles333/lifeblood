# Where each theme's art comes from

One entry a theme: what was made here, what was taken from elsewhere and under what licence.

## Voyage's art (`host/art/`)

NASA pictures are generally not under copyright in the United States and may be reused with credit, without implying
that NASA endorses anything ([NASA's media guidelines](https://www.nasa.gov/nasa-brand-center/images-and-media/)).
JPL asks for the credit given below. `tools/voyage_art.py` makes the maps from the downloads; no other downloaded
picture ships.

| Shipped | Made from | Source | Credit |
| --- | --- | --- | --- |
| `giant.jpg` | Jupiter, cylindrical map | [PIA07782](https://photojournal.jpl.nasa.gov/catalog/PIA07782) | NASA/JPL/Space Science Institute |
| `ring.jpg` | Saturn's rings | [PIA08389](https://photojournal.jpl.nasa.gov/catalog/PIA08389) | NASA/JPL/Space Science Institute |
| `ocean.jpg`, `ocean_small.jpg` | Blue Marble Next Generation (December) and the Blue Marble cloud map | [Blue Marble](https://visibleearth.nasa.gov/collection/1484/blue-marble) | NASA Earth Observatory |
| `rust.jpg`, `rust_small.jpg` | Mars, Viking MDIM 2.1 colour mosaic, level 3 tiles | [NASA Mars Trek](https://trek.nasa.gov/mars/), [USGS](https://astrogeology.usgs.gov/search/map/mars_viking_global_color_mosaic_925m) | NASA/JPL/USGS |
| `moon.jpg`, `moon_small.jpg` | LRO WAC mosaic, level 3 tiles, and the LOLA height preview | [NASA Moon Trek](https://trek.nasa.gov/moon/), [SVS 4720](https://svs.gsfc.nasa.gov/4720) | NASA/GSFC/Arizona State University, NASA's Scientific Visualization Studio |
| `rock.jpg`, `rock_a.jpg` | path traced by `tools/voyage_rock.py` from our own letter shapes (`tools/voyage_glyphs.json`); the tone is the LRO mosaic above | as above | as above |

The sun, the stars and the ships are drawn by the code. The pilot's seat's cockpit, its wear and its lettering are our own model,
path traced by `tools/seat_scene.py`: no scan, photograph, downloaded texture or AI picture. NASA cabin photographs were
looked at for comparison only and do not ship.

## Inside

- **The board** is modelled by `tools/inside/board.py` and lit by `tools/inside/bake.py` (Blender, Cycles). No scan,
  photograph, texture or third-party model goes into it; part sizes and layout are our own.
- **The ten figures** are drawn point by point in `tools/inside/glyphs.py`; no font.
- **Reference pictures** of real boards were looked at for material and light only. None is in the repo or the app.
- Nothing needs a licence or a credit.

## Jungle

`tools/jungle_assets.py` downloads these, `tools/jungle_scene.py` renders them with our own modelled leaves
(`tools/jungle_leaf.py`: outlines, veins, drops, fern, creeper; Blender, Cycles), and `tools/jungle_still.py` puts the still together. The figures are Cast's face (`cast.ttf`, under the
SIL Open Font Licence, `shaders/jungle-OFL.txt`). Everything downloaded is
[CC0](https://creativecommons.org/publicdomain/zero/1.0/).

| Taken | Used for | Source | Licence |
| --- | --- | --- | --- |
| `anthurium_botany_01` | leaf colour, background plants | [Poly Haven](https://polyhaven.com/a/anthurium_botany_01) | CC0 |
| `calathea_orbifolia_01` | background plants | [Poly Haven](https://polyhaven.com/a/calathea_orbifolia_01) | CC0 |
| `pachira_aquatica_01` | background plants | [Poly Haven](https://polyhaven.com/a/pachira_aquatica_01) | CC0 |
| `dead_tree_trunk_02` | the branch | [Poly Haven](https://polyhaven.com/a/dead_tree_trunk_02) | CC0 |
| `moss_01` | the moss | [Poly Haven](https://polyhaven.com/a/moss_01) | CC0 |
| `bark_willow` | far trunks | [Poly Haven](https://polyhaven.com/a/bark_willow) | CC0 |

## Deep

| Art | Used in | Source | Licence |
| --- | --- | --- | --- |
| Dark Rock, 1k colour and OpenGL normal | `host/deep_art.bin` (Deep's ledge), 512 square | https://polyhaven.com/a/dark_rock | CC0, https://polyhaven.com/license |

Deep's oral arms are our own: `tools/deep_bake.py` models and renders them in Blender 5.3, `tools/deep_pack.py` packs
them with the rock.

Black ice's bubbles and fractures are our own (`tools/ice_figures.py`, `tools/ice_cracks.py`, Blender 5.3;
`tools/ice_pack.py` packs them). Its far shore is real ground: the Primorsky range over Lake Baikal, rendered by
`tools/ice_lake.py` from SRTM elevation heights (NASA / USGS, public domain in the United States), tile
`N52E106.hgt.gz` from the AWS Terrain Tiles open data set
(`https://s3.amazonaws.com/elevation-tiles-prod/skadi/N52/N52E106.hgt.gz`, sha256
`446c50fb665bb4d982c480046f41abfa1bea91817ca43483eff69beb063dcd50`). The tile itself does not ship. Photographs of
real lakes were looked at for comparison; none is used in the art.

## Vendored code

`host/stb_image.h` is [stb_image](https://github.com/nothings/stb) by Sean Barrett, public domain (or MIT; the file
says both at its end).

`host/webp/` is the lossless decoder of [libwebp](https://chromium.googlesource.com/webm/libwebp) 1.6.0, BSD 3-clause
(`host/webp/COPYING`, `PATENTS`); version and checksum in the scene README, "Packed pictures".

## Window

- **The street** is computed as out-of-focus lights by `tools/window_bokeh.py`; **the sill** is modelled and path
  traced by `tools/window_sill.py` (Blender, Cycles). No scan, photograph, texture or third-party model goes into either.
- **The water, the fog and the ten wiped figures** are computed by `tools/window_glass.py`
  and `tools/window_water.py`; no font.
- **Reference photographs** of misted and rain-wet windows were looked at for material and light only. None is in the
  repo or the app.
- Nothing needs a licence or a credit.

## Desert
- Rock surface, Poly Haven, CC0 (https://polyhaven.com/license): `rock_face_03`, `cliff_side` (2k diff, disp).
- Dune, stones, shadows: our own geometry, `tools/desert_*.py`.
- Reference photos for judging only, not shipped or committed (Wikimedia Commons CC0 / CC BY dune photos).

## The Shore
- Rocks: Poly Haven, CC0 (https://polyhaven.com/license): `namaqualand_boulder_02`, `namaqualand_boulder_03`,
  `namaqualand_boulder_05`, `boulder_01` (2k); the headland: `namaqualand_cliff_02` and `coastal_cliff_04` (2k).
- Cloud shapes: Poly Haven HDRI `kloofendal_38d_partly_cloudy_puresky` (4k), CC0.
- The moon's face: `host/art/moon.jpg` (NASA LRO, above).
- Sand, stones, figures, foam net and water: our own, `tools/shore_*.py` and `shaders/shore_0.frag`; no font.
- Reference photos for judging only, not shipped or committed (Wikimedia Commons, CC0 / CC BY / CC BY-SA beaches).

## Nixie
- Instrument, tubes, cathode shapes, lamps and meter: our own geometry and procedural materials, `tools/nixie_*.py`; no
  outside textures or pictures. The small lettering is Blender's built-in font (DejaVu Sans Mono based, free licence).
- Reference photos of real tubes for judging only, not shipped or committed.

## Dew web

Nothing from outside. The web and the figures' chains are laid out by `tools/web_layout.py`
and `tools/web_pack.py`; the drops of water are path traced by `tools/web_drops.py` and the dry grass is modelled and path traced by `tools/web_grass.py` in Blender. No scans, photos
or generated pictures ship. To rebuild:

    blender -b --factory-startup -P tools/web_grass.py -- OUT --samples 32
    blender -b --factory-startup -P tools/web_drops.py -- DROPS
    python3 -P tools/web_pack.py OUT DROPS && tools/shaders.sh web      (OUT may be an earlier host/web_art.bin)

## Filings

Nothing from outside. Every grain, the paper, the magnet and the drawer plates are our own geometry and procedural
materials, path traced in Blender (`tools/filings_scene.py`, `tools/filings_layout.py`, `tools/filings_pack.py`,
`../app/tools/drawer_plates_themes.py`). No scans, photos or generated pictures ship.

## Candles
- Tray, candles, wax, glass lamps: our own geometry and procedural materials, `tools/candles_*.py`; flames drawn in our
  own shader. No outside textures, models or pictures.
- Reference photos of real candles for judging only, not shipped or committed.

## City

The land and the figures are photographs of real cities by night, taken by NASA astronaut crews on the International
Space Station (US public domain, credit NASA / Johnson Space Center; no photographer is named on these three, no
partner agency, no logo). The window, pane, sill and beacon are our own (`tools/city_*.py`).

- `iss069e091732`, Baku: the near land, its bay and coast. https://images.nasa.gov/details/iss069e091732
- `iss032e017547`, Istanbul: the far shore, the near streets, the figures and the colon. https://images.nasa.gov/details/iss032e017547
- `iss030e099324`, Dubai: the highway over the water. https://images.nasa.gov/details/iss030e099324

`tools/city_land.py` fetches `https://images-assets.nasa.gov/image/<id>/<id>~orig.jpg` and pins each file's sha256. It
smooths the colour noise, takes the sensor's floor to black, removes red lamps (red belongs to the ask), lays the
pictures in perspective and cuts the figures' streets from them.

The lock and picker pictures are renders of the scene, so they carry the same photographs. The drawer's plates
(`app/tools/drawer_plates.py city`) are our own models. The credit also ships in `next/src/main/assets/licences/nasa.txt`.

## Honeycomb
- Comb, honey, drip, bees and drawer plates: our own geometry and procedural materials, path traced in Blender
  (`tools/hive_*.py`, `../app/tools/drawer_plates_themes.py`). No outside textures, models or pictures.
- Reference photos of real comb and bees for judging only, not shipped or committed.
