# Pictures and code from elsewhere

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

The sun, the stars and the ships are drawn by the code.

## Vendored code

`host/stb_image.h` is [stb_image](https://github.com/nothings/stb) by Sean Barrett, public domain (or MIT; the file
says both at its end).
