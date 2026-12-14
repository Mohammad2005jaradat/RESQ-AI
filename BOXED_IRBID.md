# Irbid red-frame world

Run `pixi run python boxed_world.py` from the repository. The first run fetches the source GeoTIFFs and OSM XML with curl. The files stay cached in the repository root. The generated world, relative OBJ meshes, satellite texture, georeferenced raster, registration report and traffic waypoints live in `boxed_irbid/`. Keep them together.

On this Windows installation, double-click `run_boxed_irbid.bat`. It uses the existing Gazebo Harmonic installation in the user's gz-ws Pixi workspace and the project environment for the traffic driver. Each process uses the irbid_box transport partition. Stop traffic with Ctrl+C before closing the server so it can remove vehicles. Run only one instance in that partition.

## Registration and source data

The source reference is the 1151 × 727 PNG. The inner crop has continuous pixel edges (134,56) and (1076,653). The fit assumes an unrotated square-pixel Web Mercator screenshot. The two large roundabouts and Al-Hassan Stadium constrain one scale and two translations. King Abdullah II Park is a holdout. Inspect the control IDs, residuals, geographic edges and raster range in registration.json. One screenshot pixel represents about 3.2 m. Residuals measure control agreement, not guaranteed boundary accuracy.

The four edges define a local east/north rectangle using WGS84 radii at its center. Raster coordinates and OSM positions use the same geographic edges. Terrain heights are relative to the median surface elevation. The Copernicus DSM includes structures and vegetation. The local vertical origin uses its reported elevation, without a geoid conversion.

* Contains modified Copernicus Sentinel data (2025), Sentinel-2 L2A true colour, 28 September 2025. The crop is 303 × 191 pixels at roughly 10 m sampling. Labels and the red frame never enter the texture. Use `pixi run python boxed_world.py --rgb "path/to/licensed_rgb.tif"` for higher resolution. Supply a three-band, 8-bit, georeferenced RGB orthophoto in metres or geographic degrees covering the entire rectangle. The generator rejects missing coverage.
* Elevation uses the [Copernicus GLO-30 public dataset](https://registry.opendata.aws/copernicus-dem/). Copernicus DEM © DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018 provided under COPERNICUS by the European Union and ESA. All rights reserved.
* Road and building geometry © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. The source extract includes a margin for clipping. A new download may reflect subsequent edits.
* [Microsoft Global ML Building Footprints](https://github.com/microsoft/GlobalMLBuildingFootprints), Jordan quadkey 122112233, February 2026 release. The generator uses satellite-detected outlines only where OSM has no nearby building. It excludes low positive confidence scores, small sheds and polygons substantially intersecting mapped roads, sidewalks, pitches or park land. Unknown confidence and height fields are common. These detections can miss buildings or combine neighboring roofs.

For licensed high-resolution XYZ access, set the environment variable `IRBID_XYZ_URL` to the provider's label-free HTTPS template containing `{z}/{x}/{y}`. Use `pixi run python irbid_tiles.py --zoom 18` then `pixi run python boxed_world.py --rgb irbid_xyz.tif`. The intermediate 256-pixel tile mosaic includes a margin. Only the clipped crop enters the world. Use a provider that allows offline stitching and simulation use.

## Simulation assumptions

Exposed soil uses the clipped Sentinel raster. Procedural repeating asphalt, paver, grass, limestone and concrete samples use metre-scale UVs. The texture generator does not alter the source raster. Geometry is batched by material, with separate simplified collisions for terrain and buildings. Foliage, glazing, roof equipment and poles are visual only.

Building outlines use OSM polygons including courtyards. Where footprints overlap, buildings with reported heights or levels have priority. Heights use OSM metres or 3.1 m per tagged level. For missing data, a stable seed based on the OSM ID gives 2–4 floors for smaller buildings and 2–6 floors for larger ones. Sheds and small outbuildings use 3.2 m, industrial buildings use 6.5 m. Framed windows, flat roofs with parapets, water tanks, solar panels and limestone tones are architectural estimates.

Road widths use width or lane tags and class defaults. Dashed lane dividers, zebra crossings, 1.35 m sidewalks and 12 cm curbs are generated from the street geometry. The two mapped signalized crossings anchor roadside assemblies. Additional signals at major junctions, streetlights, passive camera housings and plantings are inferred. The lenses are static. The camera housings have no recording or sensor functionality. The placement routine checks verges, road edges, buildings and frame clearance. See `boxed_irbid/detail_counts.json` for placement counts. Tree locations inside parks and along streets are estimates, not surveyed inventories.

Mapped sports pitches receive a separate ground material and tree exclusion. Mapped marked crossings take priority over generated crossings. Raised sidewalk strips follow avenue and street edges, excluding service tracks and pedestrian paths. The extra detected buildings use simplified glazing and reduced rooftop detail for small footprints.

The traffic driver follows directed OSM edges, offsets two-way traffic to the right and rejects paths without lateral clearance. It interpolates elevation, reduces speed on roundabouts, limits acceleration and checks separation against the other controlled vehicles. Vehicles recycle at route boundaries when the entry is clear. Walkers reverse at sidewalk endpoints. This is simulated traffic with no measured counts, signal phasing, turn-restriction processing or collision response to arbitrary robots. Blocked vehicles can wait indefinitely. Use `pixi run python irbid_traffic.py --seconds 10` for a bounded test in the same partition as the running server.

## Detailed scene

Five poles use the supplied 1337 by 757 screenshot and a manual crosswalk registration. The seven upstream-facing radar cabinets are visual props. Inspect reference_sites and radars in boxed_irbid/detail_counts.json. Curb snap distances measure the adjustment after registration. They do not measure geographic accuracy.

The six overhead cards face the initial overview. Their OSM IDs and names are in boxed_irbid/landmarks.json. Rebuild with --no-labels to omit them. See IRBID_WINDOWS.md for the fast mouse controls and ROS relay. The keyboard helper yields to mouse drags.

Run `pixi run python irbid_traffic.py --check` for a ten-second offline motion test. The driver batches creation and pose updates for 100 cars, 20 buses, 30 motorcycles and 400 rigid pedestrian models. Pedestrian movement follows sampled sidewalks without skeletal animation. The proximity check uses conservative circles, so close parallel traffic may queue.
